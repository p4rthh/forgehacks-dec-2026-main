import { spawnSync } from "node:child_process";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { COPY } from "../src/copy";
import replies from "../src/lib/service-replies.json";
import everyRow from "./every-row.json";
import { PNG_900 } from "./files";
import { createMomenMock, WORKER } from "./momen-mock";
import { waitForResult } from "./steps";

// The security headers of next.config.ts, on the built sites, and the guard on a live build. The pages
// run here with WebGL and pictures on, against stand-ins, and no request may break the policy.

const SERVICE = "http://127.0.0.1:8766";
const MOMEN = "http://127.0.0.1:8767/graphql";
const CORS = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };
const upload = { name: "invented.png", mimeType: "image/png", buffer: PNG_900 };

/** Everything the browser refuses under the policy, from the page and from its workers. */
async function watch(page: Page) {
  const refused: string[] = [];
  page.on("console", (message) => {
    if (message.text().includes("Content Security Policy")) refused.push(message.text());
  });
  await page.exposeFunction("cspViolation", (what: string) => refused.push(what));
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => (window as any).cspViolation(`${e.violatedDirective} ${e.blockedURI}`));
  });
  return refused;
}

const drawn = async (page: Page, picture: ReturnType<Page["getByRole"]>) => {
  await expect(picture).toBeVisible();
  // A refused blob: address would leave a broken picture behind.
  await expect.poll(() => picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
};

for (const [port, connect] of [
  [3100, "connect-src 'self'"],
  [3101, `connect-src 'self' ${SERVICE} ${new URL(MOMEN).origin}`],
] as const) {
  test(`the site on port ${port} sends the security headers, and may talk only to its own services`, async ({ request }) => {
    for (const path of ["/", "/check", "/login"]) {
      const headers = (await request.get(`http://localhost:${port}${path}`)).headers();
      const policy = headers["content-security-policy"].split("; ");
      expect(policy, path).toContain(connect);
      expect(policy, path).toContain("default-src 'self'");
      expect(policy, path).toContain("frame-ancestors 'none'");
      expect(headers["x-content-type-options"]).toBe("nosniff");
      expect(headers["x-frame-options"]).toBe("DENY");
      expect(headers["referrer-policy"]).toBe("no-referrer");
      expect(headers["permissions-policy"]).toBe("camera=(), microphone=(), geolocation=()");
      expect(headers["x-powered-by"]).toBeUndefined();
    }
  });
}

test.describe("under the policy", () => {
  test.use({ baseURL: "http://localhost:3101" });

  test("the home page draws its fox", async ({ page }) => {
    test.setTimeout(120_000);
    const refused = await watch(page);
    await page.goto("/");
    await page.waitForSelector("canvas[data-ready]", { state: "attached", timeout: 90_000 });
    await page.waitForLoadState("networkidle");
    expect(refused).toEqual([]);
  });

  test("the check shows the picked pictures, sends them and shows the result", async ({ page }) => {
    const refused = await watch(page);
    const reply = { ...everyRow, id: "0123456789abcdef", invented: false };
    await page.route(`${SERVICE}/api/checks`, (route) => route.fulfill({ status: 201, headers: CORS, json: reply }));
    await page.goto("/check");
    await page.getByLabel("Picture or PDF of the promise").setInputFiles(upload);
    await page.getByLabel("Photo or PDF of the contract").setInputFiles(upload);
    await expect(page.locator("main img[src^='blob:']")).toHaveCount(2);
    for (const picture of await page.locator("main img[src^='blob:']").all()) await drawn(page, picture);
    await page.getByRole("button", { name: "Compare", exact: true }).click();
    await waitForResult(page);
    expect(refused).toEqual([]);
  });

  test("the message check shows the picture and its answer", async ({ page }) => {
    const words = COPY.en.message;
    const refused = await watch(page);
    await page.route(`${SERVICE}/api/message-check`, (route) =>
      route.fulfill({ headers: CORS, json: replies.message_check.signs_found_without_consent }),
    );
    await page.goto("/message");
    await page.getByLabel(COPY.en.upload.addImage).setInputFiles(upload);
    await page.getByRole("button", { name: words.next }).click();
    await page.getByRole("button", { name: words.consent.agree }).click();
    await drawn(page, page.getByRole("img", { name: words.picture }));
    expect(refused).toEqual([]);
  });

  test("logging in and opening a case", async ({ page }) => {
    const refused = await watch(page);
    const mock = createMomenMock();
    await page.route(MOMEN, (route) => {
      if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: CORS });
      const body = route.request().postDataJSON();
      const token = route.request().headers().authorization?.replace("Bearer ", "") ?? null;
      return route.fulfill({ headers: CORS, json: mock.answer(body.query, body.variables, token) });
    });
    await page.goto(`/login?next=${encodeURIComponent("/cases/102")}`);
    await page.getByLabel("Username").fill(WORKER.username);
    await page.getByLabel("Password", { exact: true }).fill(WORKER.password);
    await page.getByRole("button", { name: "Log in", exact: true }).click();
    await expect(page).toHaveURL("/cases/102");
    await expect(page.locator("[data-fact]").first()).toBeVisible();
    expect(refused).toEqual([]);
  });
});

test("only a live Vercel build insists on both https addresses", async ({}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "No browser here: once is enough.");
  /** Loads next.config.ts as `next build` does, with these settings and no others. */
  const load = (settings: Record<string, string>) => {
    const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(NEXT_|VERCEL)/.test(name)));
    const script =
      'require("next/dist/server/config").default("phase-production-build", process.cwd()).catch((e) => { console.error(e.message); process.exit(1); });';
    return spawnSync(process.execPath, ["-e", script], { cwd: join(__dirname, ".."), env: { ...env, ...settings } as NodeJS.ProcessEnv, encoding: "utf8" });
  };
  const hosted = { NEXT_PUBLIC_SAMEDEAL_API_URL: "https://check.invented.example", NEXT_PUBLIC_MOMEN_GRAPHQL_URL: "https://momen.invented.example/graphql" };

  expect(load({}).status).toBe(0);
  expect(load({ VERCEL_ENV: "preview" }).status).toBe(0);
  expect(load({ NEXT_PUBLIC_SAMEDEAL_API_URL: "https://half typed" }).status).toBe(0); // no crash outside a live build
  expect(load({ VERCEL_ENV: "production", ...hosted }).status).toBe(0);
  for (const [name, value] of [
    ["NEXT_PUBLIC_SAMEDEAL_API_URL", ""],
    ["NEXT_PUBLIC_SAMEDEAL_API_URL", "check.invented.example"],
    ["NEXT_PUBLIC_SAMEDEAL_API_URL", "https://half typed"],
    ["NEXT_PUBLIC_MOMEN_GRAPHQL_URL", ""],
    ["NEXT_PUBLIC_MOMEN_GRAPHQL_URL", "http://momen.invented.example/graphql"],
  ]) {
    const result = load({ VERCEL_ENV: "production", ...hosted, [name]: value });
    expect(result.status, `${name}=${value}`).toBe(1);
    expect(result.stderr).toContain(`${name} must be set to an https:// address`);
  }
});
