import { expect, test, type Page, type Route } from "@playwright/test";
import { COPY } from "../src/copy";
import { SERVICE_CODES } from "../src/lib/api/types";
import replies from "../src/lib/service-replies.json";
import everyRow from "./every-row.json";
import { openRows, waitForResult } from "./steps";

// This build of the app has NEXT_PUBLIC_SAMEDEAL_API_URL=http://127.0.0.1:8766
// (npm run build:service), where the real check service runs in e2e/endpoint.spec.ts.
// Here every call to it is mocked, so these tests need no service.
test.use({ baseURL: "http://localhost:3101" });

const CHECKS = "http://127.0.0.1:8766/api/checks";
const CORS = { "access-control-allow-origin": "*" };

// Engine output with every kind of row (web/scripts/build-demo-data.py), returned as if a real check had made it.
const REPLY = { ...everyRow, id: "0123456789abcdef", invented: false };

async function fillForm(page: Page, promise: "text" | "image" = "text") {
  await page.goto("/check");
  if (promise === "text") {
    await page.getByLabel("Promise text").fill("Basic pay: AED 2,000 per month.");
  } else {
    await page.getByLabel("Picture or PDF of the promise").setInputFiles({
      name: "promise.png",
      mimeType: "image/png",
      buffer: Buffer.from([0x89, 0x50, 0x4e, 0x47]),
    });
  }
  await page.getByLabel("Photo or PDF of the contract").setInputFiles({
    name: "contract.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4"),
  });
}

test("sends the documents to POST /api/checks and shows the engine's answer", async ({ page }, testInfo) => {
  let body = "";
  let contentType = "";
  await page.route(CHECKS, async (route) => {
    const request = route.request();
    body = request.postData() ?? "";
    contentType = (await request.allHeaders())["content-type"] ?? "";
    expect(request.method()).toBe("POST");
    await route.fulfill({ status: 201, headers: CORS, json: REPLY });
  });

  await fillForm(page);
  await expect(page.getByTestId("not-connected")).toHaveCount(0);
  await page.getByRole("button", { name: "Compare", exact: true }).click();

  await waitForResult(page);
  expect(contentType).toContain("multipart/form-data");
  expect(body).toContain('name="promise_text"');
  expect(body).toContain("Basic pay: AED 2,000 per month.");
  expect(body).toContain('name="contract_file"; filename="contract.pdf"');
  expect(body).not.toContain('name="promise_file"');

  await expect(page.locator("[data-fact]")).toHaveCount(11);
  // The service said this is not an invented example, so no banner.
  await expect(page.getByText("Invented example.", { exact: false })).toHaveCount(0);
  await expect(page.locator('[data-fact="basic_pay"]')).toContainText("Changed: worse");
  await page.screenshot({ path: `screens/${testInfo.project.name}-9-uploaded-result.png`, fullPage: true });
});

test("sends a picture of the promise as promise_file", async ({ page }) => {
  let body = "";
  await page.route(CHECKS, async (route) => {
    body = route.request().postData() ?? "";
    await route.fulfill({ status: 200, headers: CORS, json: REPLY });
  });
  await fillForm(page, "image");
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await waitForResult(page);
  expect(body).toContain('name="promise_file"; filename="promise.png"');
  expect(body).not.toContain('name="promise_text"');
});

// Every error code in api/README.md, with the HTTP status the service sends it with and a phrase
// that only that code's message contains. The first test below fails if a code is added or removed
// in types.ts without being listed here.
const CODES: [number, (typeof SERVICE_CODES)[number], RegExp][] = [
  [400, "invalid_request_length", /did not arrive complete/],
  [400, "invalid_multipart", /sent in a form the service could not read/],
  [400, "empty_request", /Nothing was sent/],
  [400, "missing_contract_file", /The contract is missing/],
  [400, "exactly_one_promise_required", /Send one promise only/],
  [400, "empty_file", /A file is empty/],
  [400, "empty_promise_text", /promise text is empty/],
  [400, "invalid_promise_text", /could not be read as text/],
  [413, "text_too_long", /20,000 characters at most/],
  [403, "origin_refused", /does not allow this website/],
  [403, "cors_preflight_refused", /refused this website's request before it was sent/],
  [404, "not_found", /wrong address/],
  [413, "payload_too_large", /files together are too large/],
  [413, "file_too_large", /A file is too large/],
  [413, "image_size_limit", /over 50 megapixels/],
  [415, "unsupported_media_type", /did not accept the way the files were sent/],
  [415, "unsupported_file_type", /This type of file is not accepted/],
  [415, "office_file", /save it as a PDF, and add the PDF/],
  [422, "invalid_image", /picture could not be opened/],
  [422, "invalid_pdf", /PDF could not be opened/],
  [422, "pdf_too_slow", /took too long to open/],
  [422, "password_protected_pdf", /locked with a password/],
  [422, "too_many_pages", /20 pages at most/],
  [422, "not_a_contract", /no job terms .* in the contract file/],
  [422, "no_terms_in_promise", /no job terms in the promise/],
  [422, "needs_retake", /Take the photo again, closer and in good light/],
  [429, "rate_limited", /Wait a few minutes and try again/],
  [429, "daily_limit_reached", /reached its limit for today/],
  [502, "reader_failed", /could not read the documents/],
  [503, "reader_not_connected", /cannot read documents yet/],
  [503, "service_busy", /Wait a minute and try again/],
  [504, "timeout", /took too long/],
];

const UNKNOWN = /for a reason this app does not know/;

test("every error code has its own English and Hindi message", () => {
  expect(CODES.map(([, code]) => code).sort()).toEqual([...SERVICE_CODES].sort());
  for (const lang of ["en", "hi"] as const) {
    const messages = SERVICE_CODES.map((code) => COPY[lang].problems[code]);
    for (const message of messages) expect(message.trim().length).toBeGreaterThan(10);
    expect(new Set(messages).size, `${lang}: two codes share a message`).toBe(messages.length);
  }
});

async function refuse(page: Page, status: number, body: object | string, language: "en" | "hi" = "en") {
  await page.route(CHECKS, (route: Route) =>
    typeof body === "string"
      ? route.fulfill({ status, headers: CORS, body })
      : route.fulfill({ status, headers: CORS, json: body }),
  );
  await fillForm(page);
  if (language === "hi") await page.getByRole("button", { name: "हिन्दी" }).click();
  await page.getByRole("button", { name: COPY[language].upload.submit, exact: true }).click();
  return page.locator('p[role="alert"]');
}

for (const [status, code, message] of CODES) {
  test(`shows its own message for ${code} (HTTP ${status})`, async ({ page }) => {
    const alert = await refuse(page, status, { error: code });
    await expect(alert).toContainText(message);
    await expect(alert).not.toContainText(UNKNOWN);
    // For whoever runs the service: the status and the code.
    await expect(alert).toContainText(`HTTP ${status}, ${code}`);
    // Nothing was invented, and nothing has to be chosen again: back on the upload screen, and the form can be used again.
    await expect(page).toHaveURL("/check");
    await expect(page.getByLabel("Promise text")).toHaveValue("Basic pay: AED 2,000 per month.");
    await expect(page.getByTestId("file")).toContainText("contract.pdf");
    await expect(page.getByRole("button", { name: "Compare", exact: true })).toBeEnabled();
  });
}

// What the app does not know gets a safe general message, never a guess from the words in it.
const UNKNOWN_REPLIES: [string, number, object | string, string | null][] = [
  ["a code it has no wording for", 429, { error: "something_new" }, "something_new"],
  ["a code that only looks like a known one", 413, { error: "file_too_large_probably" }, "file_too_large_probably"],
  ["a code with the words of a known one", 422, { error: "pdf_invalid" }, "pdf_invalid"],
  ["an error that is not a code", 400, { error: "Reader failed! Try the PDF again." }, null],
  ["no error field", 502, { message: "origin refused" }, null],
  ["a reply that is not JSON", 500, "not json", null],
];

for (const [name, status, body, code] of UNKNOWN_REPLIES) {
  test(`gives a general message for ${name}`, async ({ page }) => {
    const alert = await refuse(page, status, body);
    await expect(alert).toContainText(UNKNOWN);
    await expect(alert).toContainText(code === null ? `HTTP ${status}` : `HTTP ${status}, ${code}`);
    // Not worded as any specific problem.
    for (const [, , specific] of CODES) await expect(alert).not.toContainText(specific);
  });
}

test("shows the Hindi message when Hindi is chosen", async ({ page }) => {
  const alert = await refuse(page, 415, { error: "unsupported_file_type" }, "hi");
  await expect(alert).toContainText(COPY.hi.problems.unsupported_file_type);
  await expect(alert).toContainText("HTTP 415, unsupported_file_type");
});

test("shows document, page and reason for needs_retake in English and Hindi", async ({ page }) => {
  const body = {
    error: "needs_retake",
    needs_retake: true,
    issues: [
      {
        code: "low_resolution",
        document: "contract",
        page: 1,
        message: "Retake the photo with at least 900 pixels on its longer side.",
        details: { width: 640, height: 480, min_long_side: 900 },
      },
    ],
  };
  const enAlert = await refuse(page, 422, body, "en");
  await expect(enAlert).toContainText(COPY.en.problems.needs_retake);
  // No reason in this reply, as from an older service: its own English is shown.
  await expect(enAlert).toContainText("Contract, Page 1: Retake the photo with at least 900 pixels on its longer side.");
  await expect(enAlert).toContainText("HTTP 422, needs_retake");

  const hiAlert = await refuse(page, 422, body, "hi");
  await expect(hiAlert).toContainText(COPY.hi.problems.needs_retake);
  await expect(hiAlert).toContainText("अनुबंध, पन्ना 1: Retake the photo with at least 900 pixels on its longer side.");
  await expect(hiAlert).toContainText("HTTP 422, needs_retake");
});

test("words each photo problem in the chosen language, with the page", async ({ page }) => {
  const issue = { code: "unreadable_file", document: "contract", page: 2, message: "Page 2 is too dark.", details: { reason: "too_dark" } };
  const body = { error: "needs_retake", needs_retake: true, issues: [issue] };
  const enAlert = await refuse(page, 422, body, "en");
  await expect(enAlert).toContainText(`Contract, Page 2: ${COPY.en.problems.retakeReason.too_dark}`);

  const hiAlert = await refuse(page, 422, body, "hi");
  await expect(hiAlert).toContainText(`अनुबंध, पन्ना 2: ${COPY.hi.problems.retakeReason.too_dark}`);
});

test("says so when the service cannot be reached", async ({ page }) => {
  await page.route(CHECKS, (route) => route.abort("connectionrefused"));
  await fillForm(page);
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await expect(page.locator('p[role="alert"]')).toContainText("Could not reach the checking service");
});

test("says so when the reply is not a check result", async ({ page }) => {
  await page.route(CHECKS, (route) => route.fulfill({ status: 200, headers: CORS, json: { hello: "world" } }));
  await fillForm(page);
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await expect(page.locator('p[role="alert"]')).toContainText("reply this app cannot understand");
});

test("a total nobody printed is shown as worked out", async ({ page }) => {
  await page.route(CHECKS, (route) => route.fulfill({ status: 200, headers: CORS, json: replies.contract_check }));
  await fillForm(page);
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await expect(page).toHaveURL(/\/result$/, { timeout: 15_000 });
  await openRows(page);
  await expect(page.locator('[data-fact="total_pay"]')).toContainText("Worked out by us, not printed");
  await expect(page.locator('[data-fact="total_pay"]')).toContainText("No total is printed in this document.");
});

test("similar jobs: nothing is sent before the person agrees, and invented listings say so", async ({ page }) => {
  const sent: unknown[] = [];
  await page.route(CHECKS, (route) => route.fulfill({ status: 200, headers: CORS, json: REPLY }));
  await page.route("http://127.0.0.1:8766/api/job-market", async (route) => {
    sent.push(route.request().postDataJSON());
    await route.fulfill({ status: 200, headers: CORS, json: replies.job_market.found });
  });
  await fillForm(page);
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await waitForResult(page);
  await expect(page.getByText("This sends the job title and the country to Kariaa", { exact: false })).toBeVisible();
  expect(sent).toEqual([]);

  await page.getByRole("button", { name: "Agree and look" }).click();
  const found = page.getByTestId("similar-jobs");
  await expect(found).toContainText("2,500 to 3,500 AED");
  await expect(found.getByText("Invented listing").first()).toBeVisible();
  await expect(found.getByRole("link")).toHaveCount(0);
  expect(sent).toEqual([{ job_title: "Cleaner", country: "AE", monthly_pay: 1200, currency: "AED", consent: true }]);
});

test("similar jobs: an answer without consent is said plainly", async ({ page }) => {
  await page.route(CHECKS, (route) => route.fulfill({ status: 200, headers: CORS, json: REPLY }));
  await page.route("http://127.0.0.1:8766/api/job-market", (route) =>
    route.fulfill({ status: 200, headers: CORS, json: replies.job_market.without_consent }),
  );
  await fillForm(page);
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await waitForResult(page);
  await page.getByRole("button", { name: "Agree and look" }).click();
  await expect(page.getByTestId("similar-jobs")).toContainText("Nothing was looked up");
  await expect(page.getByTestId("similar-jobs")).toContainText("Nothing was sent to Kariaa.");
});

test("a promise the contract leaves out comes before a change for the better", async ({ page }) => {
  const reply = structuredClone(REPLY);
  // Only the better change (allowances) and the omission (days off) are left.
  reply.facts = reply.facts.filter((row) => row.fact !== "basic_pay" && row.fact !== "job_title");
  await page.route(CHECKS, (route) => route.fulfill({ status: 200, headers: CORS, json: reply }));
  await fillForm(page);
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await waitForResult(page);
  await expect(page.locator("[data-biggest]")).toHaveAttribute("data-biggest", "days_off");
  await expect(page.locator("[data-biggest]")).toContainText("Not written");
});

test("several files dropped at once are refused, not cut down to the first", async ({ page }) => {
  await page.goto("http://localhost:3101/check");
  const files = await page.evaluateHandle(() => {
    const data = new DataTransfer();
    for (const name of ["page-1.png", "page-2.png"]) data.items.add(new File(["x"], name, { type: "image/png" }));
    return data;
  });
  await page.locator("section", { hasText: "The contract" }).dispatchEvent("drop", { dataTransfer: files });
  await expect(page.locator('p[role="alert"]')).toContainText("Only one file fits here.");
  await expect(page.getByTestId("file")).toHaveCount(0);
});

test("shows every kind of row the engine can produce", async ({ page }) => {
  await page.route(CHECKS, (route) => route.fulfill({ status: 200, headers: CORS, json: REPLY }));
  await fillForm(page);
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await waitForResult(page);
  const facts = page.locator("[data-fact]");
  await expect(facts).toHaveCount(11);
  // Every kind of row the engine can produce, worst first.
  expect(await facts.evaluateAll((items) => items.map((i) => [i.getAttribute("data-fact"), i.getAttribute("data-kind")]))).toEqual([
    ["basic_pay", "worse"],
    ["job_title", "undetermined"],
    ["allowances", "better"],
    ["days_off", "omitted"],
    ["probation_days", "neither"],
    ["passport_kept_by_employer", "contractOnly"],
    ["daily_hours", "unreadable"],
    ["contract_length_months", "disagree"],
    ["recruitment_fees_paid_by", "disagree"],
    ["total_pay", "rounding"],
    ["deductions_permitted", "same"],
  ]);

  // The most important change, first and huge.
  const biggest = page.locator('[data-biggest="basic_pay"]');
  await expect(biggest).toContainText("2,000 AED a month");
  await expect(biggest).toContainText("1,200 AED a month");
  await expect(biggest).toContainText("800 AED a month less than promised.");

  // Closed: the values and a label. The same ones are folded away.
  const basicPayRow = page.locator('[data-fact="basic_pay"]');
  await expect(basicPayRow).toContainText("Changed: worse");
  await expect(basicPayRow.locator("blockquote").first()).toBeHidden();
  await expect(page.locator('[data-fact="total_pay"]')).toBeHidden();
  for (const [status, count] of [["changed", 3], ["missing", 3], ["cannot_verify", 3], ["same", 2]]) {
    await expect(page.locator(`[data-count="${status}"] strong`)).toHaveText(String(count));
  }
  // A sign is one quiet line in each row it was seen in, and explained once, in the first.
  await expect(page.locator('[data-sign="deception"]')).toHaveCount(2);
  await expect(basicPayRow.locator("[data-sign]")).toHaveText("Warning sign: Deception");
  await expect(page.locator('[data-indicator="deception"]')).toHaveCount(1);
  await expect(page.locator('[data-indicator="deception"]')).toBeHidden();
  await basicPayRow.locator("summary").click();
  await expect(basicPayRow.locator("blockquote").first()).toBeVisible();
  await openRows(page);

  const row = (fact: string) => page.locator(`[data-fact="${fact}"]`);

  // Worse: both sides and the Arabic quote.
  const basicPay = row("basic_pay");
  await expect(basicPay).toContainText("The contract is worse for the worker than the promise.");
  await expect(basicPay.getByText("2,000 AED a month").first()).toBeVisible();
  await expect(basicPay.getByText("1,200 AED a month").first()).toBeVisible();
  await expect(basicPay.locator('blockquote[lang="ar"]')).toHaveAttribute("dir", "rtl");

  // Each sign once, with the terms it was seen in and its ILO quote and page.
  const sign = (indicator: string) => page.locator(`[data-indicator="${indicator}"]`);
  const deception = sign("deception");
  await expect(deception).toContainText("Deception");
  await expect(deception).toContainText("Basic pay · Job");
  await expect(deception.getByRole("link", { name: /ILO indicators of forced labour, 2025 revised edition, section 3\.2/ })).toBeVisible();
  await expect(deception).toContainText("False promises may concern not only wages and working conditions");
  await expect(deception).toContainText("Page 5");

  await expect(page.locator('[data-fact="job_title"]')).toContainText('The warning sign "Deception" is explained under Basic pay.');

  // Better: shown, never with a warning.
  await expect(row("allowances")).toContainText("Changed: better");
  await expect(row("allowances").getByText("1,100 AED a month").first()).toBeVisible();
  await expect(page.locator('[data-facts~="allowances"]')).toHaveCount(0);

  // Different, direction unclear.
  await expect(row("job_title")).toContainText("Changed");
  await expect(row("job_title")).toContainText("We cannot tell which is better for the worker");

  // Same within currency rounding: the signed percent and the rate date.
  await expect(row("total_pay")).toContainText("apart from currency conversion");
  await expect(row("total_pay").locator("[data-rounding]")).toContainText("+0.03%");
  await expect(row("total_pay").locator("[data-rounding]")).toContainText("2026-09-30");
  await expect(row("total_pay").locator("[data-rounding]")).toContainText("0.5%");
  await expect(row("deductions_permitted")).toContainText("Same");

  // Cannot verify says why: unreadable, or the two readings disagreed.
  await expect(row("daily_hours")).toContainText("could not be read from the document");
  await expect(row("contract_length_months")).toContainText("the readings did not match");
  await expect(row("contract_length_months")).toContainText("Reading 1: 24 months. Reading 2: 12 months.");

  // The three Missing cases.
  await expect(row("days_off")).toContainText("Not in the contract");
  await expect(row("probation_days")).toContainText("Neither document says this.");
  await expect(row("passport_kept_by_employer")).toContainText("Only in the contract");

  // Warnings also appear on Cannot verify and Missing rows.
  const debt = sign("debt_bondage");
  await expect(row("recruitment_fees_paid_by")).toContainText("Cannot verify");
  await expect(debt).toContainText("Debt bondage");
  await expect(debt).toContainText("No recruitment fees or related costs");
  await expect(debt).toContainText("Page 12");
  const passport = sign("retention_of_identity_documents");
  await expect(passport).toContainText("Retention of identity documents");
  await expect(passport).toContainText("at any time, without needing prior approval");
  await expect(passport).toContainText("Page 10");
});

test("the result goes: change, terms, keep, similar jobs, what to do next", async ({ page }) => {
  await page.route(CHECKS, (route) => route.fulfill({ status: 200, headers: CORS, json: REPLY }));
  await fillForm(page);
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await waitForResult(page);
  await expect(page.locator("main h2")).toHaveText([
    "Basic pay", "Every term", "Keep this result", "Pay for similar jobs", "What you can do next",
  ]);
});

interface FeeCase {
  name: string;
  change: { status: string; promise: string | null; contract: string | null; amounts: (number | string | null)[]; compared: string };
  kind: string;
  /** What each paper says, in the closed row and in the summary. */
  shown: [string, string];
  label?: string;
  says?: string;
  hindi?: string;
}

for (const { name, change, kind, shown, label, says, hindi } of [
  {
    name: "that appears without a payer is a change",
    change: { status: "missing", promise: "none", contract: null, amounts: [0, 65000], compared: "changed" },
    kind: "worse",
    shown: ["No one", "65,000 INR, not clear who pays"],
  },
  {
    name: "is a change when only the amount differs",
    change: { status: "same", promise: "worker", contract: "worker", amounts: [10000, 65000], compared: "changed" },
    kind: "worse",
    shown: ["Worker, 10,000 INR", "Worker, 65,000 INR"],
  },
  {
    name: "is shown when only the contract gives an amount and nobody is named",
    change: { status: "missing", promise: null, contract: null, amounts: [null, 65000], compared: "missing" },
    kind: "contractOnly",
    shown: ["Does not say who pays", "65,000 INR, not clear who pays"],
  },
  {
    name: "is not called the same when an amount cannot be verified",
    change: { status: "same", promise: "worker", contract: "worker", amounts: [10000, "unreadable"], compared: "cannot_verify" },
    kind: "unreadable",
    shown: ["Worker, 10,000 INR", "Worker, amount: cannot verify"],
  },
  {
    name: "of zero is shown when nobody is named",
    change: { status: "missing", promise: null, contract: "worker", amounts: [0, 65000], compared: "changed" },
    kind: "worse",
    shown: ["0 INR, not clear who pays", "Worker, 65,000 INR"],
  },
  {
    name: "that changes is not judged when it is not clear who pays",
    change: { status: "cannot_verify", promise: "employer", contract: "unreadable", amounts: [20000, 65000], compared: "changed" },
    kind: "undetermined",
    shown: ["Employer, 20,000 INR", "65,000 INR, not clear who pays"],
  },
  {
    name: "that changes is not judged when nobody is named",
    change: { status: "missing", promise: null, contract: null, amounts: [10000, 65000], compared: "changed" },
    kind: "undetermined",
    shown: ["10,000 INR, not clear who pays", "65,000 INR, not clear who pays"],
  },
  {
    name: "in one paper and a payer in the other cannot be compared",
    change: { status: "missing", promise: "worker", contract: null, amounts: [null, 65000], compared: "missing" },
    kind: "uncomparable",
    shown: ["Worker", "65,000 INR, not clear who pays"],
    says: "so we do not guess. The promise says who pays: Worker. The contract does not say.",
  },
  {
    name: "with a payer only in the promise never says the contract said no",
    change: { status: "missing", promise: "none", contract: null, amounts: [null, null], compared: "missing" },
    kind: "omitted",
    shown: ["No one", "Does not say who pays"],
    label: "Only in the promise",
    says: "The promise says who pays: No one. The contract does not say.",
    hindi: "वादे में लिखा है कि शुल्क कौन देगा: कोई नहीं। अनुबंध में नहीं लिखा कि कौन देगा।",
  },
  {
    name: "with a payer only in the contract says the promise does not say",
    change: { status: "missing", promise: null, contract: "worker", amounts: [null, null], compared: "missing" },
    kind: "contractOnly",
    shown: ["Does not say who pays", "Worker"],
    label: "Only in the contract",
    says: "The contract says who pays: Worker. The promise does not say.",
    hindi: "अनुबंध में लिखा है कि शुल्क कौन देगा: कामगार। वादे में नहीं लिखा कि कौन देगा।",
  },
] as FeeCase[]) {
  test(`a recruitment fee ${name}`, async ({ page }) => {
    const side = (value: string | number | null, unit: string | null = null) => ({
      status: value === null ? "not_stated" : value === "unreadable" ? "cannot_verify" : "read",
      value: value === "unreadable" ? null : value,
      unit,
      page: value === null ? null : 1,
      source_text: value === null ? null : `Quote ${value}`,
      reading_a: value === "unreadable" ? null : value,
      reading_b: value === "unreadable" ? null : value,
    });
    const payer = { fact: "recruitment_fees_paid_by" };
    const reply = {
      ...REPLY,
      facts: REPLY.facts.map((row) =>
        row.fact === payer.fact
          ? { ...payer, status: change.status, promise: { ...payer, ...side(change.promise) }, contract: { ...payer, ...side(change.contract) } }
          : row,
      ),
      recruiter_facts: {
        recruitment_fee_amount: { promise: side(change.amounts[0], "INR"), contract: side(change.amounts[1], "INR") },
        fee_comparison: { status: change.compared, change_direction: change.compared === "changed" ? "worse" : null },
      },
    };
    await page.route(CHECKS, (route) => route.fulfill({ status: 200, headers: CORS, json: reply }));
    await fillForm(page);
    await page.getByRole("button", { name: "Compare", exact: true }).click();
    await waitForResult(page);
    const row = page.locator(`[data-fact="${payer.fact}"]`);
    await expect(row).toHaveAttribute("data-kind", kind);
    for (const text of shown) await expect(row.locator("summary")).toContainText(text);
    await openRows(page);
    if (change.amounts[1] !== null) await expect(row).toContainText(`Quote ${change.amounts[1]}`);
    if (label) await expect(row.locator("summary")).toContainText(label);
    if (says) await expect(row).toContainText(says);
    if (label) await expect(row.locator('[data-side-status="not_stated"]')).toContainText("Does not say who pays");
    await expect(row).not.toContainText("Not in the contract");
    await expect(page.getByRole("region", { name: "Summary of the result" })).toContainText(
      `Who pays recruitment fees: Promised: ${shown[0]} → Contract: ${shown[1]}`,
    );
    if (hindi) {
      await page.getByRole("button", { name: "हिन्दी" }).first().click();
      await expect(row).toContainText(hindi);
    }
  });
}
