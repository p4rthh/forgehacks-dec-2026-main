import { expect, test, type Page } from "@playwright/test";
import { COPY } from "../src/copy";
import { away, briefService, busy, good, nonsense, STAND_IN } from "./brief-mock";
import { createMomenMock, SUPPORT } from "./momen-mock";

// The brief on a shared case, on the service build (port 3101). Momen and the brief address are stand-ins
// here, except in the last test, which asks the real check service.
test.use({ baseURL: "http://localhost:3101", reducedMotion: "reduce" });

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = () => null;
  });
});

/** Logs the support group in against the Momen stand-in. `real` says the saved cases are not invented. */
async function support(page: Page, { real = false } = {}) {
  const mock = createMomenMock();
  await page.route("http://127.0.0.1:8767/graphql", async (route) => {
    const cors = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const body = route.request().postDataJSON();
    const token = route.request().headers().authorization?.replace("Bearer ", "") ?? null;
    let reply = JSON.stringify(mock.answer(body.query, body.variables, token));
    if (real) reply = reply.replaceAll('"invented":true', '"invented":false');
    await route.fulfill({ headers: cors, json: JSON.parse(reply) });
  });
  await page.goto("/login?next=%2Fcases");
  await page.getByLabel("Username").fill(SUPPORT.username);
  await page.getByLabel("Password", { exact: true }).fill(SUPPORT.password);
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page).toHaveURL("/cases");
}

const openCase = (page: Page) => page.locator('a[href="/cases/102"]').click();
const approve = (page: Page) => page.getByRole("button", { name: COPY.en.cases.brief.approve });

test("a shared real case asks for its brief without saying it is invented", async ({ page }) => {
  const sent = await briefService(page, good);
  await support(page, { real: true });
  await openCase(page);
  await expect(page.getByText(STAND_IN.en)).toBeVisible();
  await expect(page.getByText(COPY.en.cases.brief.draft)).toBeVisible();

  const body = sent.at(-1);
  expect(body.case.id).toBe("102");
  expect(body.case.invented).toBe(false);
  expect(body.matches.every((match: { invented: boolean }) => match.invented === false)).toBe(true);
  expect(Object.keys(body.case).sort()).toEqual(
    ["contractLanguage", "country", "facts", "id", "invented", "openedOn", "recruiter", "status", "warnings"],
  );
  expect(JSON.stringify(body)).not.toContain("source_text");

  await page.getByRole("button", { name: "हिन्दी" }).click();
  await expect(page.getByText(STAND_IN.hi)).toBeVisible();
  await expect(page.getByText(COPY.hi.cases.brief.draft)).toBeVisible();
});

for (const [name, failure, message] of [
  ["busy", busy, "errorOther"],
  ["talking nonsense", nonsense, "errorOther"],
  ["away", away, "errorOffline"],
] as const) {
  test(`a service that is ${name} shows a failure with a retry, in both languages`, async ({ page }) => {
    let working = false;
    await briefService(page, (route, sent) => (working ? good : failure)(route, sent));
    await support(page);
    await openCase(page);
    const alert = page.getByRole("region", { name: COPY.en.cases.brief.title }).getByRole("alert");
    await expect(alert).toHaveText(COPY.en.cases[message]);
    // Nothing that looks like a finished brief.
    await expect(approve(page)).toHaveCount(0);

    await page.getByRole("button", { name: "हिन्दी" }).click();
    await expect(page.getByText(COPY.hi.cases[message])).toBeVisible();

    working = true;
    await page.getByRole("button", { name: COPY.hi.cases.tryAgain }).click();
    await expect(page.getByText(STAND_IN.hi)).toBeVisible();
    await expect(page.getByText(COPY.hi.cases[message])).toHaveCount(0);
  });
}

test("the real check service accepts what the page sends and writes the brief", async ({ page }) => {
  // CI starts the service (.github/workflows/web.yml). On your own machine see web/README.md.
  test.skip(!process.env.CI && process.env.SAMEDEAL_REAL_ENDPOINT !== "1", "needs the real check service");
  await support(page, { real: true });
  const answer = page.waitForResponse((r) => r.url().endsWith("/api/case-brief") && r.request().method() === "POST");
  await openCase(page);
  const response = await answer;
  expect(response.status()).toBe(200);
  const brief = await response.json();
  expect(brief.run.outcome).toBe("code_only");
  expect(brief.invented).toBe(false);
  await expect(page.getByText(brief.sections.summary[0].en)).toBeVisible();
  await expect(approve(page)).toBeVisible();
});
