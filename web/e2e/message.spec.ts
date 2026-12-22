import { expect, test, type Page } from "@playwright/test";
import { COPY } from "../src/copy";
import { SCAM_CHECK_CODES, type MessageCheckResult } from "../src/lib/message-check";
import replies from "../src/lib/service-replies.json";
import { PNG } from "./files";
import { followNav } from "./steps";

// The message check, with the service mocked (see upload.spec.ts). The replies are real output of the service's code.
test.use({ baseURL: "http://localhost:3101" });

const CHECK = "http://127.0.0.1:8766/api/message-check";
const CORS = { "access-control-allow-origin": "*" };
const REPLIES = replies.message_check as unknown as Record<string, MessageCheckResult>;
const words = COPY.en.message;

// The messages scripts/build-service-replies.py had checked.
const RISKY =
  "We are hiring drivers in Dubai.\nGive your original passport to our agent.\nYou must pay a registration fee of Rs 5000 first.\nWrite to invented.recruiter@gmail.com";
const HINDI = "दुबई में ड्राइवर की नौकरी है।";

/** Answers every check with `reply` and keeps what was sent. */
async function serve(page: Page, reply: object, status = 200) {
  const sent: string[] = [];
  await page.route(CHECK, async (route) => {
    sent.push(route.request().postData() ?? "");
    await route.fulfill({ status, headers: CORS, json: reply });
  });
  return sent;
}

async function write(page: Page, message: string) {
  await page.goto("/message");
  await page.getByLabel(words.textLabel).fill(message);
  await page.getByRole("button", { name: words.next }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(words.consent.title);
}

const agree = (page: Page) => page.getByRole("button", { name: words.consent.agree }).click();
const heading = (page: Page) => page.getByRole("heading", { level: 1 });

async function expectNoSidewaysScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
}

test("marks each found line and puts its signs with it", async ({ page }, testInfo) => {
  const sent = await serve(page, REPLIES.signs_found_by_all);
  await page.goto("/check");
  await followNav(page, COPY.en.nav.message);
  await write(page, RISKY);
  expect(sent).toHaveLength(0);
  // The exact consent words, with both services named.
  for (const line of [words.consent.intro, words.consent.adaption, words.consent.kariaa, words.consent.removed, words.consent.remains]) {
    await expect(page.locator("main")).toContainText(line);
  }
  await agree(page);

  await expect(heading(page)).toHaveText(words.state.signs_found);
  await expect(heading(page)).toBeFocused();
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatch(/name="consent"\s+true/);

  await expect(page.locator("mark")).toHaveText(RISKY.split("\n"));
  const first = page.locator("[data-found]").first();
  await expect(first).toContainText(words.sign.deception);
  await expect(first).toContainText(words.sign.urgency_pressure);
  // A code this app does not know is still shown.
  await expect(first).toContainText(words.otherSign);
  await expect(first).toContainText(words.found.Kariaa);
  await expect(first.getByRole("link", { name: /ILO indicators of forced labour/ })).toBeVisible();
  await expect(page.locator("[data-code]")).toHaveCount(REPLIES.signs_found_by_all.warnings.length);

  // Missing information stands apart from the signs.
  const missing = page.locator("section", { has: page.getByRole("heading", { name: words.missing }) }).last();
  await expect(missing.locator("[data-code]")).toHaveCount(1);
  await expect(missing).toContainText(words.sign.no_company_named);
  await expect(missing).toContainText(words.noLine);
  await expect(page.getByText(words.privacy)).toBeVisible();
  await expectNoSidewaysScroll(page);
  await page.screenshot({ path: `screens/${testInfo.project.name}-12-message-signs.png`, fullPage: true });
});

test("without consent it says so, and says who did not check", async ({ page }) => {
  const sent = await serve(page, REPLIES.signs_found_without_consent);
  await write(page, RISKY);
  await page.getByRole("button", { name: words.consent.refuse }).click();
  await expect(heading(page)).toHaveText(words.state.signs_found);
  expect(sent[0]).toMatch(/name="consent"\s+false/);
  await expect(page.getByText(words.kariaaNotSent)).toBeVisible();
  await expect(page.getByText(words.maybeSent)).toHaveCount(0);
  await expect(page.locator("mark")).toHaveText(RISKY.split("\n").slice(1));
});

// Every result without a sign: its heading, the notice beside it, and what was not checked.
const EMPTY: [string, string, string, string[]][] = [
  ["no_signs_found", words.state.no_signs_found, words.noSigns, []],
  ["no_signs_in_translation", words.state.no_signs_in_translation, words.noSignsInTranslation, []],
  ["model_could_not_check", words.state.could_not_check, words.noSigns, [words.modelFailed]],
  ["kariaa_could_not_check", words.state.could_not_check, words.noSigns, [words.kariaaFailed]],
  ["could_not_check_in_fixture_mode", words.state.could_not_check, words.noSigns, [words.kariaaNotSent, words.maybeSent]],
];
for (const [name, title, notice, notes] of EMPTY) {
  test(`${name}: never shown as an all-clear`, async ({ page }) => {
    await serve(page, REPLIES[name]);
    await write(page, "An invented message.");
    await agree(page);
    await expect(heading(page)).toHaveText(title);
    await expect(page.locator("main").getByText(notice, { exact: true })).toBeVisible();
    await expect(page.getByText(words.privacy)).toBeVisible();
    await expect(page.locator("mark")).toHaveCount(0);
    for (const note of [words.modelFailed, words.kariaaFailed, words.kariaaNotSent, words.maybeSent]) {
      await expect(page.getByText(note, { exact: true })).toHaveCount(notes.includes(note) ? 1 : 0);
    }
  });
}

test("a translated line is labelled, and the message itself stays", async ({ page }) => {
  await serve(page, REPLIES.signs_found_in_translation);
  await write(page, HINDI);
  await agree(page);
  await expect(page.getByRole("region", { name: words.fromTranslation }).locator("mark")).toHaveText("There is a driver job in Dubai.");
  await expect(page.getByRole("region", { name: words.sheet })).toContainText(HINDI);
});

test("an Arabic line reads right to left, and a quote that is nowhere in the message is still shown", async ({ page }) => {
  const [sign] = REPLIES.signs_found_without_consent.warnings;
  const arabic = "سلم جواز سفرك الأصلي للوكيل على WhatsApp.";
  await serve(page, { ...REPLIES.signs_found_by_all, warnings: [{ ...sign, quote: arabic }, { ...sign, quote: "Not in the message" }] });
  await write(page, `مطلوب سائقون في دبي.\n\n  ${arabic}  `);
  await agree(page);
  const line = page.getByRole("region", { name: words.sheet }).locator("p", { has: page.locator("mark") });
  await expect(line).toHaveCSS("direction", "rtl");
  await expect(line).toHaveAttribute("data-arabic", "true");
  await expect(page.getByRole("region", { name: words.otherLines }).locator("mark")).toHaveText("Not in the message");
});

test("sends a picture, and shows the words read from it", async ({ page }) => {
  const sent = await serve(page, REPLIES.signs_found_without_consent);
  await page.goto("/message");
  await page.getByLabel(COPY.en.upload.addImage).setInputFiles({ name: "message.png", mimeType: "image/png", buffer: PNG });
  await expect(page.getByTestId("file")).toContainText("message.png");
  await page.getByRole("button", { name: words.next }).click();
  await agree(page);
  await expect(page.getByRole("region", { name: words.fromPicture }).locator("mark")).toHaveCount(3);
  await expect(page.getByRole("img", { name: words.picture })).toBeVisible();
  expect(sent[0]).toContain('name="message_file"; filename="message.png"');
  expect(sent[0]).not.toContain('name="message_text"');
});

test("the Back button keeps the message, and a new check starts empty", async ({ page }) => {
  await serve(page, REPLIES.no_signs_found);
  await page.goto("/message");
  await page.getByLabel(words.textLabel).fill(RISKY);
  await page.getByRole("button", { name: words.next }).evaluate((next: HTMLButtonElement) => (next.click(), next.click()));
  await expect(heading(page)).toHaveText(words.consent.title);
  await page.goBack();
  await expect(page.getByLabel(words.textLabel)).toHaveValue(RISKY);
  await page.getByRole("button", { name: words.next }).click();
  await agree(page);
  await expect(heading(page)).toHaveText(words.state.no_signs_found);
  await page.getByRole("button", { name: words.again }).click();
  await expect(page.getByLabel(words.textLabel)).toHaveValue("");
});

test("waiting can be stopped, and a late answer is not shown", async ({ page }) => {
  let answer = () => {};
  await page.route(CHECK, async (route) => {
    await new Promise<void>((done) => (answer = done));
    await route.fulfill({ headers: CORS, json: REPLIES.no_signs_found }).catch(() => {});
  });
  await write(page, RISKY);
  await agree(page);
  await expect(heading(page)).toHaveText(words.checking);
  await page.getByRole("button", { name: words.stop }).click();
  await expect(heading(page)).toHaveText(words.consent.title);
  answer();
  await page.waitForTimeout(300);
  await expect(heading(page)).toHaveText(words.consent.title);
});

test("a refusal is explained, and the message can be sent again", async ({ page }) => {
  await serve(page, { error: "rate_limited" }, 429);
  await write(page, RISKY);
  await agree(page);
  const alert = page.locator('p[role="alert"]');
  await expect(alert).toContainText(COPY.en.problems.rate_limited);
  await expect(alert).toContainText("HTTP 429, rate_limited");
  await expect(alert).toBeFocused();
  await expect(page.getByRole("button", { name: words.consent.agree })).toBeEnabled();
});

test("an error code that is the name of something in JavaScript still gets words, and a new message clears it", async ({ page }) => {
  await serve(page, { error: "toString" }, 400);
  await write(page, RISKY);
  await agree(page);
  const alert = page.locator('p[role="alert"]');
  await expect(alert).toContainText(COPY.en.problems.unknown);
  await page.goBack();
  await page.getByLabel(words.textLabel).fill("Another message");
  await page.goForward();
  await expect(heading(page)).toHaveText(words.consent.title);
  await expect(alert).toHaveCount(0);
});

test("an empty message is not sent on, and the example is labelled invented", async ({ page }) => {
  await page.goto("/message");
  await page.getByRole("button", { name: words.next }).click();
  await expect(page.locator('p[role="alert"]')).toHaveText(words.empty);
  await page.getByRole("button", { name: words.tryExample }).click();
  await expect(page.getByText(COPY.en.invented)).toBeVisible();
  await page.getByLabel(words.textLabel).fill("My own message");
  await expect(page.getByText(COPY.en.invented)).toHaveCount(0);
});

test("every sign and state is worded in both languages, without a verdict", () => {
  for (const lang of ["en", "hi"] as const) {
    const { sign, state, otherSign } = COPY[lang].message;
    for (const code of SCAM_CHECK_CODES) expect(sign[code].length).toBeGreaterThan(10);
    const all = [...Object.values(sign), ...Object.values(state), otherSign].join(" ");
    expect(all).not.toMatch(/scam|fraud|illegal|धोखा|ठगी|घोटाला|अवैध/i);
  }
});

test("shows the result in Hindi", async ({ page }) => {
  await serve(page, REPLIES.model_could_not_check);
  await write(page, RISKY);
  await agree(page);
  await page.getByRole("button", { name: "हिन्दी" }).click();
  const hindi = COPY.hi.message;
  await expect(heading(page)).toHaveText(hindi.state.could_not_check);
  for (const text of [hindi.noSigns, hindi.modelFailed, hindi.privacy]) await expect(page.getByText(text)).toBeVisible();
});
