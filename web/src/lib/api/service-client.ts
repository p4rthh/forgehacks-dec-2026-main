// Talks to the real check service: POST /api/checks (GitHub issue #19).
// Sends multipart with promise_text or promise_file, plus contract_file.
// Replies with the CheckResult shape from api/formats.py.
// Results are kept in memory only. Documents and quotes are never written to storage.

import type { CheckInput, CheckProgress, CheckResult, CheckStarted, RetakeIssue } from "./types";
import { isServiceCode, ServiceError } from "./types";

const TIMEOUT_MS = 180_000;
const results = new Map<string, CheckResult>();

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

export function createServiceClient(baseUrl: string) {
  return {
    async startCheck(input: Extract<CheckInput, { kind: "upload" }>): Promise<CheckStarted> {
      let response: Response;
      try {
        response = await fetch(`${baseUrl}/api/checks`, {
          method: "POST",
          body: formFor(input),
          credentials: "omit",
          signal: AbortSignal.timeout(TIMEOUT_MS),
        });
      } catch (error) {
        // A refused origin and a switched-off service look the same to the browser.
        throw new ServiceError(error instanceof DOMException && error.name === "TimeoutError" ? "timeout" : "unreachable");
      }
      if (!response.ok) throw await errorFrom(response);
      let body: unknown;
      try {
        body = await response.json();
      } catch {
        throw new ServiceError("badReply", response.status);
      }
      if (!isCheckResult(body)) throw new ServiceError("badReply", response.status);
      results.set(body.id, body);
      return { id: body.id };
    },

    owns(id: string): boolean {
      return results.has(id);
    },

    async getProgress(id: string): Promise<CheckProgress> {
      const result = this.require(id);
      // The service answers once both readings are finished.
      return { id, invented: result.invented, reading_a: "done", reading_b: "done" };
    },

    async getResult(id: string): Promise<CheckResult> {
      return this.require(id);
    },

    require(id: string): CheckResult {
      const result = results.get(id);
      if (!result) throw new Error(`No result for ${id} on this device`);
      return result;
    },
  };
}
