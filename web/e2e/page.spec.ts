import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { EXAMPLE_TERMS } from "../src/components/home/example-terms";

// The home page below the big phone: the two papers, the case that is handed over, the last screen and the menu.
// As in story.spec.ts nothing is drawn, only the clock runs.
const drawNothing = () => {
  for (const name of ["drawElements", "drawArrays", "drawElementsInstanced", "drawArraysInstanced"] as const) WebGL2RenderingContext.prototype[name] = () => {};
};
const ready = (page: Page) => page.waitForSelector("canvas[data-ready]", { state: "attached", timeout: 60_000 });
const jump = (page: Page, selector: string) =>
  page.locator(selector).first().evaluate((e) => window.scrollTo({ top: e.getBoundingClientRect().top + scrollY - innerHeight * 0.1, behavior: "instant" }));
const lit = (page: Page) => page.locator("[data-term][data-lit]").count();
const lines = EXAMPLE_TERMS.length * 2;
/** Whether the marker lies over a value, all the way. */
const marked = (page: Page, paper: string, fact: string, yes: boolean) =>
  expect
    .poll(() =>
      page.locator(`[data-paper="${paper}"] [data-term="${fact}"] dd > span`).first().evaluate((e) => {
        const { content, transform } = getComputedStyle(e, "::before");
        return content !== "none" && new DOMMatrix(transform === "none" ? "" : transform).a > 0.99;
      }),
    )
    .toBe(yes);

test("the two papers show the values of the invented demo case", () => {
  type Facts = Record<string, { status: string; value: unknown; unit: string | null }>;
  const demo = JSON.parse(readFileSync(join(__dirname, "../../testset/demo/expected.json"), "utf8")) as { promise_expected: Facts; contract_expected: Facts };
  // The check compares these; the agent's name, licence and fee are not terms of the job.
  expect(EXAMPLE_TERMS.map(({ fact }) => fact)).toEqual(Object.keys(demo.contract_expected).filter((fact) => !fact.startsWith("recruiting_agent") && fact !== "recruitment_fee_amount"));
  for (const { fact, offer, contract, addedUp } of EXAMPLE_TERMS) {
    const { status, ...printed } = demo.contract_expected[fact];
    expect(status, fact).toBe("read");
    expect(contract, fact).toEqual(printed);
    if (addedUp) expect(demo.promise_expected[fact].status, fact).toBe("not_stated");
    else expect(offer, fact).toEqual({ value: demo.promise_expected[fact].value, unit: demo.promise_expected[fact].unit });
  }
});

test.describe("with motion", () => {
  test.beforeEach(async ({ page }) => {
    test.setTimeout(120_000);
    await page.addInitScript(drawNothing);
  });

  test("a link lands on the papers, they are read line by line, and stay read", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await expect(page.getByRole("heading", { name: "What we check" })).toBeInViewport();
    // Some and not all of them at one and the same moment.
    await page.waitForFunction((all) => {
      const n = document.querySelectorAll("[data-term][data-lit]").length;
      return n > 0 && n < all;
    }, lines, { timeout: 30_000 });
    await expect(page.locator("[data-read]")).toHaveCount(1, { timeout: 40_000 });
    expect(await lit(page)).toBe(lines);
    await marked(page, "contract", "basic_pay", true);
    await marked(page, "contract", "daily_hours", false);
    await jump(page, "#support-groups");
    await page.waitForTimeout(300);
    await jump(page, "#what-we-check");
    expect(await lit(page)).toBe(lines);
  });

  test("papers left half read are finished", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await expect.poll(() => lit(page), { timeout: 30_000 }).toBeGreaterThan(0);
    await jump(page, "footer");
    await expect(page.locator("[data-read]")).toHaveCount(1);
    expect(await lit(page)).toBe(lines);
  });

  test("papers passed unseen wait, and are read when the reader comes up to them", async ({ page }) => {
    await page.goto("/#support-groups");
    await ready(page);
    await jump(page, "footer");
    await page.waitForTimeout(500);
    expect(await lit(page)).toBe(0);
    await jump(page, "#what-we-check");
    await expect(page.locator("[data-read]")).toHaveCount(1, { timeout: 60_000 });
  });

  test("the last lines are still read one by one when the fox has left a small window", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 600 });
    await page.goto("/#what-we-check");
    await ready(page);
    await expect.poll(() => lit(page), { timeout: 30_000 }).toBeGreaterThan(0);
    // The top of the papers at the top of the window: the fox is above it.
    await page.locator("[data-paper]").first().evaluate((e) => window.scrollTo({ top: e.getBoundingClientRect().top + scrollY, behavior: "instant" }));
    await page.waitForTimeout(150);
    expect(await lit(page)).toBeLessThan(lines);
    await expect(page.locator("[data-read]")).toHaveCount(1, { timeout: 40_000 });
  });

  test("the case is handed over once", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    const picture = page.locator("[data-play]"), card = page.locator("#support-groups ul").last();
    await expect(picture).toHaveAttribute("data-play", "wait");
    // On a phone this link is behind the menu.
    await page.locator("a[href='#support-groups']").first().evaluate((link: HTMLElement) => link.click());
    await expect(picture).toHaveAttribute("data-play", "on", { timeout: 15_000 });
    await expect.poll(() => card.evaluate((e) => new DOMMatrix(getComputedStyle(e).transform).isIdentity), { timeout: 15_000 }).toBe(true);
    await jump(page, "footer");
    await jump(page, "#support-groups");
    await expect(picture).toHaveAttribute("data-play", "on");
  });

  test("changing the language while the papers are read changes the words and keeps the marks", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await expect.poll(() => lit(page), { timeout: 30_000 }).toBeGreaterThan(0);
    const before = await lit(page);
    // The switch is in the bar, which has left the screen.
    await page.getByRole("button", { name: "हिन्दी" }).dispatchEvent("click");
    await expect(page.locator("#check-title")).toHaveText("हम क्या जाँचते हैं");
    expect(await lit(page)).toBeGreaterThanOrEqual(before);
    await expect(page.locator("[data-read]")).toHaveCount(1, { timeout: 40_000 });
  });

  test("the last button works while the fox is there", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await jump(page, "footer");
    await page.getByRole("main").getByRole("link", { name: "Try now" }).last().click();
    await expect(page).toHaveURL("/check");
  });
});

test.describe("without motion or 3D", () => {
  const complete = async (page: Page) => {
    await expect(page.locator("[data-still]")).toHaveCount(1);
    await expect(page.locator("[data-unread]")).toHaveCount(0);
    await marked(page, "contract", "basic_pay", true);
    await expect(page.getByText("3 changed, 8 the same")).toBeVisible();
    // Finished before anyone has scrolled to it.
    expect(await page.locator("#support-groups ul").last().evaluate((e) => new DOMMatrix(getComputedStyle(e).transform).isIdentity)).toBe(true);
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    expect(content).toBeLessThanOrEqual(screen);
  };

  test("reduced motion: every section is finished", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    await complete(page);
  });

  test("no WebGL: every section is finished", async ({ page }) => {
    await page.addInitScript(() => {
      const get = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, ...rest: unknown[]) {
        return kind.startsWith("webgl") ? null : (get as (...a: unknown[]) => unknown).call(this, kind, ...rest);
      } as typeof get;
    });
    await page.goto("/");
    await complete(page);
  });
});

test.describe("the ways around", () => {
  test.use({ reducedMotion: "reduce" });

  test("the footer leads to a message, a new check and logging in", async ({ page }) => {
    await page.goto("/");
    const footer = page.getByRole("contentinfo");
    for (const [name, href] of [["Check a message", "/message"], ["New check", "/check"], ["Log in", "/login"]]) await expect(footer.getByRole("link", { name })).toHaveAttribute("href", href);
  });

  for (const lang of ["en", "hi"])
    test(`the menu button of the bar is in the window on every phone: ${lang}`, async ({ page }) => {
      await page.addInitScript((saved) => localStorage.setItem("samedeal.lang", saved), lang);
      await page.setViewportSize({ width: 320, height: 740 });
      await page.goto("/");
      await expect(page.locator("html")).toHaveAttribute("lang", lang);
      const bar = page.getByRole("banner");
      for (const width of [320, 355, 360, 375, 390, 412, 420]) {
        await page.setViewportSize({ width, height: 740 });
        await expect(bar.locator('a[href="/check"]')).toBeVisible({ visible: width >= 360 });
        const button = (await bar.locator('[aria-controls="home-menu"]').boundingBox())!;
        // Its cross or lines end in line with the page: the button reaches 10 px into the margin of 20.
        expect(button.x + button.width, `${width} px`).toBeLessThanOrEqual(width - 10);
      }
    });

  test("the bar, or its menu on a narrow screen, leads to every section", async ({ page }) => {
    await page.goto("/");
    const bar = page.getByRole("banner"), narrow = page.viewportSize()!.width <= 1024;
    const open = bar.getByRole("button", { name: "Open menu" });
    if (!narrow) await expect(open).toBeHidden();
    for (const [name, id] of [["What we check", "#what-we-check"], ["For support groups", "#support-groups"]]) {
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
      if (narrow) await open.click();
      await bar.getByRole("link", { name }).click();
      await expect(page).toHaveURL(new RegExp(`${id}$`));
      await expect(page.locator("main").getByRole("heading", { name })).toBeInViewport();
    }
    if (!narrow) return;
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await open.click();
    await expect(bar.getByRole("link", { name: "How it works" })).toBeVisible();
    await expect(bar.getByRole("link", { name: "Log in" }).last()).toHaveAttribute("href", "/login");
    await page.keyboard.press("Escape");
    await expect(bar.getByRole("link", { name: "How it works" })).toBeHidden();
    await expect(open).toBeFocused();
    // Tabbing out of it closes it as well.
    await open.click();
    await bar.getByRole("link", { name: "Log in" }).last().focus();
    await page.keyboard.press("Tab");
    await expect(bar.getByRole("link", { name: "How it works" })).toBeHidden();
  });
});
