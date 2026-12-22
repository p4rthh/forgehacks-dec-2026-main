// Talks to the real check service: POST /api/checks (GitHub issue #19).
// Sends multipart with promise_text or promise_file, plus contract_file.
// Replies with the CheckResult shape from api/formats.py.
// Checks and results are kept in memory only. Documents and quotes are never written to storage.

import type { CheckInput, CheckProgress, CheckResult, CheckStarted, RetakeIssue } from "./types";
import { isServiceCode, ServiceError } from "./types";

/** The upload has a limit of its own, the longest the service allows one (api/README.md, "Live timing"). */
const UPLOAD_TIMEOUT_MS = 300_000;
/** Starts when the last byte has left, so a slow connection takes nothing away from the reading. */
const CHECK_TIMEOUT_MS = 180_000;

/** One check, from pressing Compare until the tab is closed. */
interface Job {
  /** Part of the documents that has left, 0 to 1. */
  sent: number;
  result: CheckResult | null;
  /** Settles with the result or a ServiceError. */
  finished: Promise<CheckResult>;
}
const jobs = new Map<string, Job>();

/** The service names every refusal in an `error` field (api/README.md). Anything else has no code. */
const CODE_SHAPE = /^[a-z0-9_]{1,64}$/;

function parseRetakeIssues(body: unknown): RetakeIssue[] {
  if (!body || typeof body !== "object") return [];
  const payload = body as { needs_retake?: unknown; issues?: unknown };
  if (payload.needs_retake !== true || !Array.isArray(payload.issues)) return [];

  const parsed: RetakeIssue[] = [];
  for (const raw of payload.issues) {
    if (!raw || typeof raw !== "object") continue;
    const item = raw as {
      code?: unknown;
      document?: unknown;
      page?: unknown;
      message?: unknown;
      details?: unknown;
    };
    if (item.document !== "promise" && item.document !== "contract") continue;
    if (typeof item.page !== "number" || !Number.isInteger(item.page) || item.page < 1) continue;
    if (typeof item.message !== "string" || !item.message.trim()) continue;
    const issue: RetakeIssue = {
      code: typeof item.code === "string" ? item.code : "unreadable_file",
      document: item.document,
      page: item.page,
      message: item.message.trim(),
    };
    if (item.details && typeof item.details === "object" && !Array.isArray(item.details)) {
      issue.details = item.details as Record<string, unknown>;
    }
    parsed.push(issue);
  }
  return parsed;
}

/** Reads the error JSON the service sends. The code decides the message; nothing is guessed from words. */
async function errorFrom(response: Response): Promise<ServiceError> {
  let code: string | null = null;
  let issues: RetakeIssue[] = [];
  try {
    const body: unknown = await response.json();
    const value = body && typeof body === "object" ? (body as { error?: unknown }).error : undefined;
    if (typeof value === "string" && CODE_SHAPE.test(value)) {
      code = value;
      if (code === "needs_retake") issues = parseRetakeIssues(body);
    }
  } catch {
    // Not JSON: there is no code.
  }
  return new ServiceError(code !== null && isServiceCode(code) ? code : "unknown", response.status, code, issues);
}

function isCheckResult(value: unknown): value is CheckResult {
  if (!value || typeof value !== "object") return false;
  const body = value as Partial<CheckResult>;
  return (
    typeof body.id === "string" &&
    typeof body.invented === "boolean" &&
    Array.isArray(body.facts) &&
    Array.isArray(body.warnings) &&
    !!body.documents?.promise &&
    !!body.documents?.contract
  );
}

function formFor(input: Extract<CheckInput, { kind: "upload" }>): FormData {
  const form = new FormData();
  if ("text" in input.promise) form.append("promise_text", input.promise.text);
  else form.append("promise_file", input.promise.image);
  form.append("contract_file", input.contract);
  return form;
}

/** Sends the form and answers with the reply. `onSent` hears how much has left, 0 to 1. */
export type SendForm = (url: string, form: FormData, onSent: (part: number) => void) => Promise<Response>;

/** XMLHttpRequest, because fetch cannot tell when an upload ends. */
const sendForm: SendForm = (url, form, onSent) =>
  new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    let timer: ReturnType<typeof setTimeout>;
    const limit = (ms: number) => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        reject(new ServiceError("timeout"));
        request.abort();
      }, ms);
    };

    request.upload.onprogress = (event) => {
      // Only `onload` below says that everything has left.
      if (event.lengthComputable && event.total > 0) onSent(Math.min(event.loaded / event.total, 0.99));
    };
    request.upload.onload = () => {
      onSent(1);
      limit(CHECK_TIMEOUT_MS);
    };
    // A refused origin and a switched-off service look the same to the browser.
    request.onerror = () => reject(new ServiceError("unreachable"));
    // The browser itself can stop a request, for example when the network changes. A timeout has already rejected.
    request.onabort = () => reject(new ServiceError("unreachable"));
    request.onload = () => {
      try {
        resolve(new Response(request.responseText || null, { status: request.status }));
      } catch {
        // A status that may not carry a body.
        reject(new ServiceError("badReply", request.status || null));
      }
    };
    request.onloadend = () => clearTimeout(timer);

    request.open("POST", url);
    request.send(form);
    limit(UPLOAD_TIMEOUT_MS);
  });

let lastId = 0;

export function createServiceClient(baseUrl: string, send: SendForm = sendForm) {
  async function check(input: Extract<CheckInput, { kind: "upload" }>, onSent: (part: number) => void) {
    const response = await send(`${baseUrl}/api/checks`, formFor(input), onSent);
    if (!response.ok) throw await errorFrom(response);
    let body: unknown;
    try {
      body = await response.json();
    } catch {
      throw new ServiceError("badReply", response.status);
    }
    if (!isCheckResult(body)) throw new ServiceError("badReply", response.status);
    return body;
  }

  function jobOf(id: string): Job {
    const job = jobs.get(id);
    if (!job) throw new Error(`No check ${id} in this tab`);
    return job;
  }

  return {
    /** Answers at once; getProgress and getResult follow the check. The id is this tab's own. */
    async startCheck(input: Extract<CheckInput, { kind: "upload" }>): Promise<CheckStarted> {
      const id = `${Date.now().toString(36)}-${++lastId}`;
      const job: Job = {
        sent: 0,
        result: null,
        finished: check(input, (part) => {
          job.sent = part;
        }).then((result) => (job.result = result)),
      };
      // A failure is told to whoever asks next, not to the console.
      job.finished.catch(() => {});
      jobs.set(id, job);
      return { id };
    },

    owns(id: string): boolean {
      return jobs.has(id);
    },

    /** Throws the ServiceError when the check has failed. */
    async getProgress(id: string): Promise<CheckProgress> {
      const job = jobOf(id);
      if (job.result) return { id, invented: job.result.invented, reading_a: "done", reading_b: "done" };
      // The check may just have failed. Without a failure this carries on at once.
      await Promise.race([job.finished, Promise.resolve()]);
      // The service answers once, when both readings are finished, so neither is ever shown as done before.
      const state = job.sent < 1 ? "waiting" : "reading";
      return { id, invented: false, reading_a: state, reading_b: state, ...(job.sent < 1 && { sent: job.sent }) };
    },

    async getResult(id: string): Promise<CheckResult> {
      return jobOf(id).finished;
    },
  };
}
