import { expect, test, type Page } from "@playwright/test";
import { COPY } from "../src/copy";
import { BROKEN_PNG, PDF, PDF_TOO_MANY_PAGES, PNG, PNG_900, TEXT, TOO_BIG } from "./files";
import { openRows, waitForResult } from "./steps";

// The real thing, end to end: this build of the app (npm run build:service, port 3101) calls the
// real check service, started the way api/README.md says, in fixture mode:
//   SAMEDEAL_FAKE_READERS=1 SAMEDEAL_ALLOWED_ORIGINS=http://localhost:3101 python -m api.check_server
// Nothing is mocked here. Fixture mode returns the same explicitly invented result whatever is
// uploaded, but it still checks every uploaded file for real, so the refusals below are the service's own.
// CI starts the service (.github/workflows/web.yml). On your own machine, start it and set
// SAMEDEAL_REAL_ENDPOINT=1, or these tests are skipped.
test.skip(!process.env.CI && process.env.SAMEDEAL_REAL_ENDPOINT !== "1", "needs the real check service; see web/README.md");
test.use({ baseURL: "http://localhost:3101" });

const CHECKS = "http://127.0.0.1:8766/api/checks";
const APP_ORIGIN = "http://localhost:3101";

type Upload = { name: string; mimeType: string; buffer: Buffer };
const contractPdf: Upload = { name: "contract.pdf", mimeType: "application/pdf", buffer: PDF };

async function fillForm(page: Page, contract: Upload, promise: "text" | "image" = "text") {
  await page.goto("/check");
  if (promise === "text") {
    await page.getByLabel("Promise text").fill("Basic pay: SAR 1,800 per month. Free housing. One day off a week.");
  } else {
    await page.getByLabel("Picture or PDF of the promise").setInputFiles({ name: "promise.png", mimeType: "image/png", buffer: PNG_900 });
  }
  await page.getByLabel("Photo or PDF of the contract").setInputFiles(contract);
}

/** Presses the submit button and returns the service's answer to the request it triggered. */
async function compare(page: Page, button: string = COPY.en.upload.submit) {
  const answer = page.waitForResponse((response) => response.url() === CHECKS && response.request().method() === "POST");
  await page.getByRole("button", { name: button, exact: true }).click();
  return answer;
}

/**
 * Records the multipart body the app sends, as text, so field and file names can be read (Playwright
 * cannot read it from the response). The request then goes on to the real service unchanged.
 */
async function watchSent(page: Page): Promise<() => string> {
  const bodies: string[] = [];
  await page.route(CHECKS, async (route) => {
    bodies.push((route.request().postDataBuffer() ?? Buffer.alloc(0)).toString("latin1"));
    await route.continue();
  });
  return () => bodies.at(-1) ?? "";
}

/** Works on any screen: the language switch is in the header, and the app marks the page language. */
async function chooseHindi(page: Page) {
  await page.getByRole("button", { name: "हिन्दी" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
}

async function expectNoSidewaysScroll(page: Page) {
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width, "the page scrolls sideways").toBeLessThanOrEqual(page.viewportSize()!.width);
}

type Fact = {
  fact: string;
  status: "same" | "changed" | "missing" | "cannot_verify";
  change_direction?: "worse" | "better" | "undetermined" | null;
  currency_rounding?: object | null;
  contract: { status: string; source_text: string | null };
};
type Reply = { invented: boolean; facts: Fact[]; warnings: { fact: string; indicator: string | null }[] };

/** The label the app gives a row that changed: worse, better, or direction unclear. */
function changedKind(fact: Fact): "worse" | "better" | "undetermined" {
  return fact.change_direction === "worse" || fact.change_direction === "better" ? fact.change_direction : "undetermined";
}

/**
 * The result screen must show what the service sent, row for row. This compares the screen with the
 * service's own JSON, so it does not break when the fixture's invented values change in testset/.
 */
async function expectScreenMatches(page: Page, reply: Reply) {
  // The service says its result is invented, so the app says so.
  expect(reply.invented).toBe(true);
  await expect(page.locator(".banner")).toContainText("Invented example.");

  await openRows(page);
  const rows = page.locator("[data-fact]");
  await expect(rows).toHaveCount(reply.facts.length);
  expect(await rows.evaluateAll((items) => items.map((item) => item.getAttribute("data-fact")).sort())).toEqual(
    reply.facts.map((fact) => fact.fact).sort(),
  );
  // Worst first: the changed rows lead.
  if (reply.facts.some((fact) => fact.status === "changed")) {
    await expect(rows.first()).toHaveAttribute("data-status", "changed");
  }
  for (const status of ["changed", "missing", "cannot_verify", "same"] as const) {
    const expected = reply.facts.filter((fact) => fact.status === status).length;
    await expect(page.locator(`[data-count="${status}"] strong`)).toHaveText(String(expected));
  }

  for (const fact of reply.facts) {
    const row = page.locator(`[data-fact="${fact.fact}"]`);
    await expect(row).toHaveAttribute("data-status", fact.status);
    if (fact.status === "changed") await expect(row).toHaveAttribute("data-kind", changedKind(fact));
    if (fact.status === "same") await expect(row).toHaveAttribute("data-kind", fact.currency_rounding ? "rounding" : "same");
    // The contract's own words, from the document, are shown as they were read.
    if (fact.contract.status === "read" && fact.contract.source_text) {
      await expect(row.locator('blockquote[lang="ar"]')).toContainText(fact.contract.source_text);
    }
    // A sign is shown once, with the terms it was seen in.
    for (const warning of reply.warnings) {
      if (warning.fact !== fact.fact || !warning.indicator) continue;
      await expect(page.locator(`[data-indicator="${warning.indicator}"][data-facts~="${fact.fact}"]`)).toBeVisible();
    }
  }

  // The basic pay row: the contract is in Arabic, so it reads right to left, and it names an amount.
  const basicPay = page.locator('[data-fact="basic_pay"]');
  await expect(basicPay.locator('blockquote[lang="ar"]')).toHaveAttribute("dir", "rtl");
  await expect(basicPay.getByText("1,200 SAR a month").first()).toBeVisible();
  // A warning carries its ILO source and page.
  const warning = page.locator("[data-indicator]").first();
  await expect(warning.getByRole("link", { name: /ILO indicators of forced labour/ })).toBeVisible();
  await expect(warning).toContainText("Page ");
}

test("uploads a typed promise and a PDF contract and shows the real service's result", async ({ page }, testInfo) => {
  const sentBody = await watchSent(page);
  await fillForm(page, contractPdf);
  await expect(page.getByTestId("not-connected")).toHaveCount(0);

  const response = await compare(page);
  expect(response.status()).toBe(200);
  // The service let this app's origin in, and keeps nothing in caches.
  expect(response.headers()["access-control-allow-origin"]).toBe(APP_ORIGIN);
  expect(response.headers()["cache-control"]).toBe("no-store");
  const reply: Reply = await response.json();
  expect(reply.facts).toHaveLength(11);
  // What the service was sent: the typed promise and the contract, and no picture.
  const sent = sentBody();
  expect(sent).toContain('name="promise_text"');
  expect(sent).toContain('name="contract_file"; filename="contract.pdf"');
  expect(sent).not.toContain('name="promise_file"');

  await waitForResult(page);
  await expectScreenMatches(page, reply);
  await expectNoSidewaysScroll(page);
  await page.screenshot({ path: `screens/${testInfo.project.name}-10-real-service-result.png`, fullPage: true });
});

test("uploads a picture of the promise and a picture of the contract", async ({ page }) => {
  const sentBody = await watchSent(page);
  await fillForm(page, { name: "contract.png", mimeType: "image/png", buffer: PNG_900 }, "image");
  const response = await compare(page);
  expect(response.status()).toBe(200);
  const sent = sentBody();
  expect(sent).toContain('name="promise_file"; filename="promise.png"');
  expect(sent).toContain('name="contract_file"; filename="contract.png"');
  expect(sent).not.toContain('name="promise_text"');
  const reply: Reply = await response.json();
  await waitForResult(page);
  await expectScreenMatches(page, reply);
});

test("shows the result in Hindi", async ({ page }) => {
  await fillForm(page, contractPdf);
  const reply: Reply = await (await compare(page)).json();
  await waitForResult(page);
  await chooseHindi(page);
  const basicPay = reply.facts.find((fact) => fact.fact === "basic_pay")!;
  expect(basicPay.status).toBe("changed");
  await expect(page.locator('[data-fact="basic_pay"]')).toContainText(COPY.hi.result.kind[changedKind(basicPay)]);
  await expect(page.locator('[data-fact="basic_pay"]')).toContainText("1,200 SAR हर महीने");
});

// Real refusals. The service looks inside every file, so each of these is its own answer,
// worded by the app from the code alone.
const REFUSALS: { name: string; contract: Upload; status: number; code: string; message: string }[] = [
  {
    name: "a text file sent as the contract",
    contract: { name: "contract.txt", mimeType: "text/plain", buffer: TEXT },
    status: 415,
    code: "unsupported_file_type",
    message: COPY.en.problems.unsupported_file_type,
  },
  {
    name: "a damaged picture sent as the contract",
    contract: { name: "contract.png", mimeType: "image/png", buffer: BROKEN_PNG },
    status: 422,
    code: "invalid_image",
    message: COPY.en.problems.invalid_image,
  },
  {
    name: "a PDF with 21 pages",
    contract: { name: "contract.pdf", mimeType: "application/pdf", buffer: PDF_TOO_MANY_PAGES },
    status: 422,
    code: "too_many_pages",
    message: COPY.en.problems.too_many_pages,
  },
  {
    name: "a file over 10 MB",
    contract: { name: "contract.pdf", mimeType: "application/pdf", buffer: TOO_BIG },
    status: 413,
    code: "file_too_large",
    message: COPY.en.problems.file_too_large,
  },
];

for (const { name, contract, status, code, message } of REFUSALS) {
  test(`the real service refuses ${name}, and the person can try again`, async ({ page }, testInfo) => {
    await fillForm(page, contract);
    const response = await compare(page);
    expect(response.status()).toBe(status);
    expect(await response.json()).toEqual({ error: code });

    const alert = page.locator('p[role="alert"]');
    await expect(alert).toContainText(message);
    await expect(alert).toContainText(`HTTP ${status}, ${code}`);
    // Nothing was invented: still on the upload screen.
    await expect(page).toHaveURL("/check");
    await expect(page.locator("[data-fact]")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Compare", exact: true })).toBeEnabled();
    await expectNoSidewaysScroll(page);
    if (code === "unsupported_file_type") {
      await page.screenshot({ path: `screens/${testInfo.project.name}-11-real-service-refusal.png`, fullPage: true });
    }

    // Following the advice works: a proper contract goes through.
    await page.getByRole("button", { name: `Remove ${contract.name}` }).click();
    await page.getByLabel("Photo or PDF of the contract").setInputFiles(contractPdf);
    expect((await compare(page)).status()).toBe(200);
    await waitForResult(page);
  });
}

test("the real service's refusal is shown in Hindi when Hindi is chosen", async ({ page }) => {
  await fillForm(page, { name: "contract.txt", mimeType: "text/plain", buffer: TEXT });
  await chooseHindi(page);
  await compare(page, COPY.hi.upload.submit);
  const alert = page.locator('p[role="alert"]');
  await expect(alert).toContainText(COPY.hi.problems.unsupported_file_type);
  await expect(alert).toContainText("HTTP 415, unsupported_file_type");
});

test("the real service refuses a too-small photo and shows document, page, and retake reason", async ({ page }) => {
  await fillForm(page, { name: "small-contract.png", mimeType: "image/png", buffer: PNG });
  const response = await compare(page);
  expect(response.status()).toBe(422);
  const payload = await response.json();
  expect(payload.error).toBe("needs_retake");
  expect(payload.needs_retake).toBe(true);
  expect(payload.issues[0].document).toBe("contract");
  expect(payload.issues[0].page).toBe(1);

  const alert = page.locator('p[role="alert"]');
  await expect(alert).toContainText(COPY.en.problems.needs_retake);
  expect(payload.issues[0].details.reason).toBe("too_small");
  await expect(alert).toContainText(`Contract, Page 1: ${COPY.en.problems.retakeReason.too_small}`);
  await expect(alert).toContainText("HTTP 422, needs_retake");

  // Replacing the too-small photo with a proper contract succeeds.
  await page.getByRole("button", { name: "Remove small-contract.png" }).click();
  await page.getByLabel("Photo or PDF of the contract").setInputFiles(contractPdf);
  expect((await compare(page)).status()).toBe(200);
  await waitForResult(page);
});
