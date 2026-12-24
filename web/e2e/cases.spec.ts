import { expect, test, type Page } from "@playwright/test";
import { leadingTerm } from "../src/components/terms";
import demo from "../src/lib/api/demo-data.json";
import type { CheckResult } from "../src/lib/api/types";
import { restoreComparison, stripResult } from "../src/lib/momen/strip";
import { briefService, good, STAND_IN } from "./brief-mock";
import { createMomenMock, SUPPORT, WORKER, type SampleCase } from "./momen-mock";
import sample from "./sample-cases.json";
import { openRows, waitForResult } from "./steps";

// Login and saved cases, against the offline stand-in for Momen. The service build (port 3101) points at
// http://127.0.0.1:8767/graphql, where nothing listens: every request is answered here.
test.use({ baseURL: "http://localhost:3101", reducedMotion: "reduce" });

test.beforeEach(async ({ page }) => {
  // Without WebGL the drawn picture stays, so the tests also cover that, and stay quick.
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = () => null;
  });
});

async function connect(page: Page, cases?: SampleCase[]) {
  const mock = createMomenMock(cases);
  const sent: { query: string; variables: Record<string, any> }[] = [];
  await page.route("http://127.0.0.1:8767/graphql", async (route) => {
    const cors = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const body = route.request().postDataJSON();
    sent.push(body);
    const token = route.request().headers().authorization?.replace("Bearer ", "") ?? null;
    await route.fulfill({ headers: cors, json: mock.answer(body.query, body.variables, token) });
  });
  return sent;
}

async function logIn(page: Page, who: { username: string; password: string }, next = "/cases") {
  await page.goto(`/login?next=${encodeURIComponent(next)}`);
  await page.getByLabel("Username").fill(who.username);
  await page.getByLabel("Password", { exact: true }).fill(who.password);
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page).toHaveURL(next);
}

const fits = async (page: Page) => {
  const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  expect(content).toBeLessThanOrEqual(screen);
};

test("the fox covers its eyes for the password, and peeks only while the password is shown", async ({ page }) => {
  await page.goto("/login");
  const fox = page.locator("canvas[data-mood]");
  const password = page.getByLabel("Password", { exact: true });
  await expect(fox).toHaveAttribute("data-mood", "idle");
  await page.getByLabel("Username").focus();
  await expect(fox).toHaveAttribute("data-mood", "watch");
  await password.focus();
  await expect(fox).toHaveAttribute("data-mood", "hide");
  // By keyboard the focus goes on to the button: the eyes stay covered.
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Show password" })).toBeFocused();
  await expect(fox).toHaveAttribute("data-mood", "hide");
  await page.keyboard.press("Enter");
  await expect(fox).toHaveAttribute("data-mood", "peek");
  await page.getByRole("button", { name: "Hide password" }).click();
  await expect(fox).toHaveAttribute("data-mood", "hide");
  // In and out quickly: it ends where the focus ends.
  for (let i = 0; i < 3; i++) {
    await password.focus();
    await password.blur();
  }
  await expect(fox).toHaveAttribute("data-mood", "idle");
});

test("logging in: mistakes are explained, a new account is warned about its password", async ({ page }) => {
  const sent = await connect(page);
  await page.goto("/cases");
  await page.getByRole("main").getByRole("link", { name: "Log in" }).click();
  await expect(page).toHaveURL("/login?next=%2Fcases");
  await fits(page);

  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page.getByText("Write your username and your password.")).toBeVisible();
  await expect(page.getByLabel("Username")).toBeFocused();
  expect(sent.filter((s) => s.query.includes("authenticate"))).toHaveLength(0);

  await page.getByLabel("Username").fill(WORKER.username);
  await page.getByLabel("Password", { exact: true }).fill("wrong");
  await page.keyboard.press("Enter");
  await expect(page.getByText("The username or the password is not right.")).toBeVisible();

  await page.getByRole("button", { name: "New here? Make an account" }).click();
  await expect(page.getByText("We cannot reset it.")).toBeVisible();
  await page.getByRole("button", { name: "Make my account" }).click();
  await expect(page.getByText("Someone already uses this username.")).toBeVisible();

  await page.getByLabel("Username").fill("invented-new");
  await page.getByRole("button", { name: "Make my account" }).click();
  await expect(page).toHaveURL("/cases");
  await expect(page.getByRole("heading", { name: "Nothing saved yet" })).toBeVisible();
  await fits(page);
});

test("logging in never leads to another website", async ({ page }) => {
  await connect(page);
  for (const next of ["https://example.com/", "//example.com", "/\\example.com", "javascript:alert(1)"]) {
    await page.goto(`/login?next=${encodeURIComponent(next)}`);
    await page.evaluate(() => sessionStorage.clear());
    await page.reload();
    await page.getByLabel("Username").fill(WORKER.username);
    await page.getByLabel("Password", { exact: true }).fill(WORKER.password);
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/cases");
  }
});

test("a worker sees their own cases, shares one, stops, and deletes it", async ({ page }) => {
  const sent = await connect(page);
  await logIn(page, WORKER);
  const cards = page.getByRole("main").locator('a[href^="/cases/"]');
  await expect(cards).toHaveCount(3);
  await expect(page.locator('a[href="/cases/102"]')).toContainText("Shared with the support group");
  const mine = page.locator('a[href="/cases/103"]');
  await expect(mine).toContainText("Only you can see this");
  await fits(page);

  await mine.click();
  await expect(page.getByText("Only you", { exact: true })).toBeVisible();
  await expect(page.locator("[data-fact]")).toHaveCount(11);
  await fits(page);

  // A phone number is refused in words, and nothing is sent.
  const sharing = page.getByRole("switch", { name: "Share with the support group" });
  await page.getByText("Add the recruiter, if you want").click();
  await page.getByLabel("Recruiter's name").fill("Agent 98765 43210");
  await sharing.click();
  await expect(page.getByText("look like they hold a phone or passport number")).toBeVisible();
  await expect(sharing).not.toBeChecked();
  expect(sent.some((s) => s.query.includes("insert_case_share_one"))).toBe(false);

  await page.getByLabel("Recruiter's name").fill("Invented Agency");
  await sharing.click();
  await expect(sharing).toBeChecked();
  await expect(page.getByText("You and the support group", { exact: true })).toBeVisible();
  expect(sent.at(-1)!.variables.object).toMatchObject({ saved_case_id: 103, recruiter_name: "Invented Agency" });
  await sharing.click();
  await expect(sharing).not.toBeChecked();

  // Deleting asks once more, and can be called off.
  await page.getByRole("button", { name: "Delete this case" }).click();
  await expect(page.getByRole("button", { name: "Keep it" })).toBeFocused();
  await page.getByRole("button", { name: "Keep it" }).click();
  await page.getByRole("button", { name: "Delete this case" }).click();
  await page.getByRole("button", { name: "Delete it" }).click();
  await expect(page).toHaveURL("/cases");
  await expect(cards).toHaveCount(2);

  // Someone else's case looks the same as one that does not exist.
  await page.goto("/cases/101");
  await expect(page.getByRole("heading", { name: "Case not found" })).toBeVisible();
});

test("the support group sees shared cases only, and edits a case's progress", async ({ page }) => {
  await connect(page);
  await briefService(page, good);
  await logIn(page, SUPPORT);
  const rows = page.getByRole("main").locator('a[href^="/cases/"]');
  await expect(rows).toHaveCount(4);
  await expect(page.locator('a[href="/cases/103"]')).toHaveCount(0); // not shared
  await expect(page.locator('a[href="/cases/102"]')).toContainText("Possible match");
  // Terms nobody could read are never called unchanged.
  await expect(page.locator('a[href="/cases/104"]')).toContainText("10 terms could not be checked");
  await expect(page.getByText("It is something to check, not proof.")).toBeVisible();
  await fits(page);

  await page.locator('a[href="/cases/102"]').click();
  await expect(page.getByText("Invented Gulf Manpower")).toBeVisible();
  await page.getByRole("button", { name: "In progress" }).click();
  await expect(page.getByRole("button", { name: "In progress" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText(STAND_IN.en)).toBeVisible();
  // Six terms have a sign, and each of the three signs is explained once.
  await expect(page.locator("[data-sign]")).toHaveCount(6);
  await openRows(page);
  await expect(page.locator("[data-indicator]")).toHaveCount(3);
  await expect(page.getByRole("switch")).toHaveCount(0);
  await fits(page);
});

test("a person edits and approves the brief, and a later edit takes the approval back", async ({ page }) => {
  // The build without accounts, where the invented cases have a draft.
  // A sign seen in several terms is one line that names them all.
  const signs = page.getByRole("region", { name: "Brief" }).getByRole("listitem").filter({ hasText: "Warning sign to look into" });
  await page.goto("http://localhost:3100/cases/SD-001");
  await expect(signs).toHaveCount(1);
  await expect(signs).toContainText(/deception, about “[^”]+”, “[^”]+”\. Source/);

  await page.goto("http://localhost:3100/cases/SD-002");
  await expect(page.getByText("Draft. Check it before you use it.")).toBeVisible();
  await expect(page.getByRole("button", { name: /send/i })).toHaveCount(0);
  await expect(page.getByText("Nothing is sent from here.")).toBeVisible();

  await expect(signs).toHaveCount(2);

  await page.getByRole("button", { name: "Approve this brief" }).click();
  await expect(page.getByText("A person has to approve the brief.")).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).first().click();
  await page.getByRole("textbox", { name: "Summary" }).fill("My own first line");
  await page.getByLabel("Your name").fill("Invented Helper");
  await page.getByRole("button", { name: "Approve this brief" }).click();
  await expect(page.getByText("Approved by Invented Helper")).toBeVisible();
  await expect(page.getByText("My own first line")).toBeVisible();

  // Looking at the other language and back loses nothing.
  await page.getByRole("button", { name: "हिन्दी" }).click();
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByText("Approved by Invented Helper")).toBeVisible();

  await page.getByRole("button", { name: "Edit" }).first().click();
  await page.getByRole("textbox", { name: "Summary" }).fill("Changed again (https://)");
  await page.getByRole("button", { name: "Done: Summary" }).click();
  await expect(page.getByText("Changed again")).toBeVisible();
  await expect(page.getByText("Draft. Check it before you use it.")).toBeVisible();
});

test("no connection says so, and trying again works", async ({ page }) => {
  await page.goto("/login");
  await page.evaluate((id) => {
    sessionStorage.setItem("samedeal.momen.session", JSON.stringify({ accountId: id, isSupport: false, token: `mock-${id}` }));
  }, WORKER.id);
  await page.route("http://127.0.0.1:8767/graphql", (route) => route.abort());
  await page.goto("/cases");
  await expect(page.getByText("Check your internet and try again.")).toBeVisible();
  await page.unroute("http://127.0.0.1:8767/graphql");
  await connect(page);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", { name: "Your saved checks" })).toBeVisible();
});

test("saving a result asks to log in, and comes back to the same unsaved result", async ({ page }) => {
  const sent = await connect(page);
  await page.route("http://127.0.0.1:8766/api/checks", (route) =>
    route.fulfill({
      status: 201,
      headers: { "access-control-allow-origin": "*" },
      json: { ...demo.result, id: "0123456789abcdef", invented: false },
    }),
  );
  await page.goto("/check");
  await page.getByLabel("Promise text").fill("Basic pay: AED 2,000 per month.");
  await page.getByLabel("Photo or PDF of the contract").setInputFiles({
    name: "contract.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4"),
  });
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await waitForResult(page);
  const path = new URL(page.url()).pathname;
  const terms = await page.locator("[data-fact]").allTextContents();
  const headline = await page.locator("[data-biggest]").getAttribute("data-biggest");

  await page.getByRole("main").getByRole("link", { name: "Save to my account" }).click();
  await expect(page).toHaveURL(`/login?next=${encodeURIComponent(path)}`);
  // One wrong try on the way must not lose the result either.
  await page.getByLabel("Username").fill(WORKER.username);
  await page.getByLabel("Password", { exact: true }).fill("wrong");
  await page.keyboard.press("Enter");
  await expect(page.getByText("The username or the password is not right.")).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(WORKER.password);
  await page.keyboard.press("Enter");

  await expect(page).toHaveURL(path);
  await expect(page.locator("[data-fact]")).toHaveCount(terms.length);
  expect(await page.locator("[data-fact]").allTextContents()).toEqual(terms);
  // Logging in saves nothing by itself.
  expect(sent.some((s) => s.query.includes("insert_"))).toBe(false);

  await page.getByLabel("Country of the job").selectOption("SA");
  await page.getByRole("button", { name: "Save to my account" }).click();
  await page.getByRole("link", { name: "Open the saved check" }).click();
  await expect(page).toHaveURL(/\/cases\/\d+$/);
  await expect(page.getByText("Only you", { exact: true })).toBeVisible();
  await expect(page.locator("[data-fact]")).toHaveCount(terms.length);
  await expect(page.locator("[data-lead]")).toHaveAttribute("data-lead", headline!);
});

test("a saved case leads with the same term as its result", () => {
  const results = [demo.result, ...demo.cases.map((c) => c.result), ...sample.cases] as unknown as CheckResult[];
  for (const result of results) {
    // Take the leading term away again and again, so that each kind of row gets to lead.
    let facts = result.facts;
    for (;;) {
      const lead = leadingTerm({ facts })?.row.fact;
      // Momen gives the rows back in any order.
      const saved = restoreComparison(stripResult({ facts, warnings: result.warnings }).rows.reverse());
      expect(leadingTerm(saved, true)?.row.fact).toBe(lead);
      if (!lead) break;
      facts = facts.filter((row) => row.fact !== lead);
    }
  }
});

test("a saved case says that a paper does not name who pays, never as if it said no", async ({ page }) => {
  // Case 102 with one term only: the promise says no one pays the recruitment fees, the contract is silent.
  const cases = (structuredClone(sample.cases) as unknown as SampleCase[]).map((c) => {
    if (c.id !== 102) return c;
    const payer = c.facts.find((f) => f.fact === "recruitment_fees_paid_by")!;
    const promise = { ...payer.promise, status: "read" as const, value: "none" };
    const contract = { ...payer.contract, status: "not_stated" as const, value: null, source_text: null, page: null };
    return { ...c, facts: [{ ...payer, status: "missing" as const, change_direction: undefined, promise, contract }], warnings: [] };
  });
  await connect(page, cases);
  await logIn(page, WORKER);
  await expect(page.locator('[data-lead="recruitment_fees_paid_by"]')).toContainText("Does not say who pays");
  await page.goto("/cases/102");
  await openRows(page);
  const row = page.locator('[data-fact="recruitment_fees_paid_by"]');
  await expect(row).toContainText("Only in the promise");
  await expect(row.locator('[data-side-status="not_stated"]')).toContainText("Does not say who pays");
  await expect(row).toContainText("The promise says who pays: No one. The contract does not say.");
  await fits(page);
});
