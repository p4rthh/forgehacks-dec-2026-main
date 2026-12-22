// Offline: npm run test:service. The replies are real output of the check service
// (scripts/build-service-replies.py). No request leaves the machine.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, test } from "node:test";

import { createServiceClient } from "./api/service-client";
import type { CheckResult } from "./api/types";
import { JobMarketError, lookupJobMarket } from "./job-market";
import type { JobMarketResult } from "./job-market";
import { checkRecruiterMessage, MessageCheckError, SCAM_CHECK_CODES } from "./message-check";
import type { MessageCheckResult } from "./message-check";

const replies = JSON.parse(readFileSync("src/lib/service-replies.json", "utf8")) as {
  message_check: Record<string, MessageCheckResult>;
  job_market: Record<string, JobMarketResult>;
  contract_check: CheckResult;
};
const URL_BASE = "http://service.invalid";
const JOB = { job_title: "Electrician", country: "AE", monthly_pay: 2000, currency: "AED" };

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

/** Answers every request with `body` and keeps what was asked. */
function serve(body: unknown, status = 200) {
  const requests: { url: string; init: RequestInit }[] = [];
  globalThis.fetch = async (url, init) => {
    requests.push({ url: String(url), init: init! });
    return Response.json(body, { status });
  };
  return requests;
}

const checkMessage = (consent = true) => checkRecruiterMessage({ message: "Invented message" }, consent, URL_BASE);
const badReply = { code: "bad_reply", status: 200 };

/** Every field of the reply, at any depth, as the path of keys that leads to it. */
function fieldsOf(value: unknown, path: string[] = []): string[][] {
  if (typeof value !== "object" || value === null) return [path];
  const inside = Object.keys(value).flatMap((key) => fieldsOf((value as Record<string, unknown>)[key], [...path, key]));
  return path.length ? [path, ...inside] : inside;
}

/** The service never sends `true` for text, a number, a list or an object, nor an object for a boolean. */
async function refusesEachBrokenField(good: object, ask: () => Promise<unknown>) {
  for (const path of fieldsOf(good)) {
    const broken = structuredClone(good) as any;
    const parent = path.slice(0, -1).reduce((at, key) => at[key], broken);
    const key = path[path.length - 1];
    parent[key] = typeof parent[key] === "boolean" ? {} : true;
    serve(broken);
    await assert.rejects(ask(), badReply, path.join("."));
  }
}

for (const [name, reply] of Object.entries(replies.message_check)) {
  test(`message check: ${name} arrives whole`, async () => {
    serve(reply);
    assert.deepEqual(await checkMessage(), reply);
  });
}

test("message check: the replies cover every state, status, kind and quote source", () => {
  const all = Object.values(replies.message_check);
  const warnings = all.flatMap((reply) => reply.warnings);
  const seen = (values: string[]) => [...new Set(values)].sort();
  assert.deepEqual(seen(all.map((r) => r.state)), [
    "could_not_check",
    "no_signs_found",
    "no_signs_in_translation",
    "signs_found",
  ]);
  for (const status of ["kariaa_status", "model_status"] as const) {
    assert.deepEqual(seen(all.map((r) => r[status])), ["checked", "could_not_check", "not_sent"]);
  }
  assert.deepEqual(seen(warnings.map((w) => w.origin)), ["Kariaa", "SameDeal"]);
  assert.deepEqual(seen(warnings.map((w) => w.severity)), ["elevated", "high", "low"]);
  assert.deepEqual(seen(warnings.map((w) => w.kind)), ["missing_information", "warning_sign"]);
  assert.deepEqual(seen(warnings.map((w) => w.quote_source)), ["english_translation", "no_line", "original_message"]);
  assert.ok(warnings.some((w) => w.source));
});

test("message check: a translation is never the clean state", async () => {
  serve(replies.message_check.no_signs_in_translation);
  const result = await checkMessage();
  assert.equal(result.state, "no_signs_in_translation");
  assert.match(result.no_signs_notice, /parts may be missing/);
});

test("message check: an unknown warning code keeps the whole result", async () => {
  const reply = replies.message_check.signs_found_by_all;
  serve(reply);
  const codes = (await checkMessage()).warnings.map((w) => w.code);
  assert.equal(codes.length, reply.warnings.length);
  assert.ok(codes.includes("a_code_kariaa_adds_later"));
  assert.ok(!(SCAM_CHECK_CODES as readonly string[]).includes("a_code_kariaa_adds_later"));
});

test("message check: the known codes are the ones docs/message-check-copy.md words", () => {
  const table = readFileSync("../docs/message-check-copy.md", "utf8").split("| `code` |")[1];
  assert.deepEqual([...table.matchAll(/^\| `([a-z0-9_-]+)` \|/gm)].map((m) => m[1]), [...SCAM_CHECK_CODES]);
});

test("message check: a reply that does not match the service is refused", async () => {
  const good = replies.message_check.signs_found_by_all;
  await refusesEachBrokenField(good, () => checkMessage());
  const [warning, ...rest] = good.warnings;
  const changes: object[] = [
    { state: "all_clear" },
    { no_signs_notice: null },
    { warnings: [null] },
    { warnings: [{ ...warning, source: null }, ...rest] },
    { model_status: "skipped" },
    { kariaa_status: "skipped" },
    ...[{ origin: "Other" }, { severity: "critical" }, { kind: "note" }, { quote_source: "ocr" }].map((change) => ({
      warnings: [{ ...warning, ...change }, ...rest],
    })),
  ];
  for (const body of [null, [], "ok"]) {
    serve(body);
    await assert.rejects(checkMessage(), badReply);
  }
  for (const change of changes) {
    serve({ ...good, ...change });
    await assert.rejects(checkMessage(), badReply, JSON.stringify(change));
  }
});

test("message check: consent and the message are sent as the service reads them", async () => {
  for (const consent of [true, false]) {
    const requests = serve(replies.message_check.no_signs_found);
    await checkMessage(consent);
    assert.equal(requests[0].url, `${URL_BASE}/api/message-check`);
    assert.equal(requests[0].init.method, "POST");
    const form = requests[0].init.body as FormData;
    assert.deepEqual([...form.entries()], [["message_text", "Invented message"], ["consent", String(consent)]]);
  }
});

test("message check: an error keeps the service's code", async () => {
  serve({ error: "invalid_consent" }, 400);
  await assert.rejects(checkMessage(), (error) => {
    assert.ok(error instanceof MessageCheckError);
    assert.deepEqual([error.code, error.status], ["invalid_consent", 400]);
    return true;
  });
});

for (const [name, reply] of Object.entries(replies.job_market)) {
  test(`similar jobs: ${name} arrives whole`, async () => {
    serve(reply);
    assert.deepEqual(await lookupJobMarket(JOB, true, URL_BASE), reply);
  });
}

test("similar jobs: no consent is a normal answer in which nothing was sent", async () => {
  serve(replies.job_market.without_consent);
  const result = await lookupJobMarket(JOB, false, URL_BASE);
  assert.equal(result.sent_to_kariaa, null);
  assert.equal(result.pay.status, "not_enough_data");
  assert.equal(result.pay.reason, "consent_needed");
  assert.equal(result.jobs.status, "not_enough_data");
  assert.deepEqual(result.notices.map((n) => n.code), ["nothing_sent", "consent_needed"]);
});

test("similar jobs: consent is sent as a JSON boolean", async () => {
  for (const consent of [true, false]) {
    const requests = serve(replies.job_market.found);
    await lookupJobMarket(JOB, consent, URL_BASE);
    assert.equal(requests[0].url, `${URL_BASE}/api/job-market`);
    assert.equal(requests[0].init.method, "POST");
    assert.equal(new Headers(requests[0].init.headers).get("content-type"), "application/json");
    assert.deepEqual(JSON.parse(String(requests[0].init.body)), { ...JOB, consent });
  }
});

test("similar jobs: a reply that does not match the service is refused", async () => {
  const good = replies.job_market.found;
  await refusesEachBrokenField(good, () => lookupJobMarket(JOB, true, URL_BASE));
  const [job, ...rest] = good.jobs.items;
  for (const change of [
    { pay: null },
    { jobs: null },
    { notices: [null] },
    { sent_to_kariaa: { role: null, location: "AE" } },
    { pay: { ...good.pay, status: "fine" } },
    { jobs: { ...good.jobs, status: "fine" } },
    { jobs: { ...good.jobs, items: [{ ...job, post_check: { status: "fine", signs: [] } }, ...rest] } },
    { jobs: { ...good.jobs, items: [{ ...job, post_check: { status: "signs_found", signs: [{ code: "x" }] } }] } },
  ]) {
    serve({ ...good, ...change });
    await assert.rejects(lookupJobMarket(JOB, true, URL_BASE), badReply, JSON.stringify(change));
  }
});

test("similar jobs: an error keeps the service's code", async () => {
  serve({ error: "unsupported_country" }, 400);
  await assert.rejects(lookupJobMarket(JOB, true, URL_BASE), (error) => {
    assert.ok(error instanceof JobMarketError);
    assert.deepEqual([error.code, error.status], ["unsupported_country", 400]);
    return true;
  });
});

test("contract check: a worked-out total keeps its mark when the result is read back", async () => {
  // The browser's own sender needs XMLHttpRequest, which Node does not have; e2e/upload.spec.ts covers it.
  const client = createServiceClient(URL_BASE, async () => Response.json(replies.contract_check));
  const { id } = await client.startCheck({
    kind: "upload",
    promise: { text: "Invented offer" },
    contract: new File(["invented"], "contract.png", { type: "image/png" }),
  });
  const result = await client.getResult(id);
  assert.deepEqual(result, replies.contract_check);
  const total = result.facts.find((row) => row.fact === "total_pay")!;
  assert.equal(total.promise.worked_out, true);
  assert.equal("worked_out" in total.contract, false);
});
