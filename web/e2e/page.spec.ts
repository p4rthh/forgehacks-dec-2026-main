import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { EXAMPLE_TERMS } from "../src/components/home/example-terms";

// The home page below the big phone: the two papers and the fox that leans on one, the case that is handed over, the last screen and the menu.
// As in story.spec.ts nothing is drawn, only the clock runs.
const drawNothing = () => {
  for (const name of ["drawElements", "drawArrays", "drawElementsInstanced", "drawArraysInstanced"] as const) WebGL2RenderingContext.prototype[name] = () => {};
};
const ready = (page: Page) => page.waitForSelector("canvas[data-ready]", { state: "attached", timeout: 60_000 });
const jump = (page: Page, selector: string) =>
  page.locator(selector).first().evaluate((e) => window.scrollTo({ top: e.getBoundingClientRect().top + scrollY - innerHeight * 0.1, behavior: "instant" }));
/** How much the offer gives way: only while the fox leans on it. */
const gives = (page: Page) => page.locator('[data-paper="offer"]').evaluate((e: HTMLElement) => e.style.rotate !== "" && e.style.translate !== "");
const leans = (page: Page, yes = true) => expect.poll(() => gives(page), { timeout: 30_000 }).toBe(yes);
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

  /** Where the canvas is, seen from the page: it goes with the page while the fox leans, and with the window otherwise. */
  const canvas = (page: Page) => page.locator("canvas").evaluate((e) => ({ held: getComputedStyle(e).position, top: e.getBoundingClientRect().top }));

  test("both papers are finished from the start, and the page just scrolls past them", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await expect(page.getByRole("heading", { name: "What we check" })).toBeInViewport();
    const [track, screen] = await page.locator("#what-we-check").evaluate((e) => [e.getBoundingClientRect().height, e.firstElementChild!.getBoundingClientRect().height]);
    expect(Math.abs(track - screen)).toBeLessThan(2);
    expect(await page.locator("[data-screen]").evaluate((e) => getComputedStyle(e).position)).not.toBe("sticky");
    for (const { fact, changed } of EXAMPLE_TERMS) for (const paper of ["offer", "contract"]) await marked(page, paper, fact, !!changed);
  });

  test("a link to the papers brings the fox, and it leans on the offer", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await leans(page);
    // Elbow and paper are moved by the same thing, so a scroll cannot part them, not even for a frame.
    await expect.poll(async () => (await canvas(page)).held).toBe("absolute");
    const parted = await page.evaluate(() => {
      const top = (selector: string) => document.querySelector(selector)!.getBoundingClientRect().top;
      const before = top("canvas") - top("[data-screen]");
      window.scrollBy({ top: 40, behavior: "instant" });
      return Math.abs(top("canvas") - top("[data-screen]") - before);
    });
    expect(parted).toBeLessThan(0.5);
    // And the picture catches up with the window.
    await expect.poll(async () => Math.abs((await canvas(page)).top)).toBeLessThan(1);
  });

  test("the fox lets go when the page goes back up, and leans again on the way down", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await leans(page);
    await jump(page, "#how-it-works");
    await leans(page, false);
    expect((await canvas(page)).held).toBe("fixed");
    await jump(page, "#what-we-check");
    await leans(page);
  });

  test("flicked past and back again, the fox is there", async ({ page }) => {
    await page.goto("/#support-groups");
    await ready(page);
    await jump(page, "footer");
    await leans(page, false);
    await jump(page, "#what-we-check");
    await leans(page);
  });

  test("in a low window the fox leans all the same", async ({ page }) => {
    await page.setViewportSize({ width: page.viewportSize()!.width, height: 600 });
    await page.goto("/#what-we-check");
    await ready(page);
    // Its feet, or the edge its elbow is on, have to be in the window first.
    await page.locator("[data-fox=check]").evaluate((e) => window.scrollTo({ top: e.getBoundingClientRect().bottom + scrollY - innerHeight * 0.8, behavior: "instant" }));
    await leans(page);
  });

  test("the case is handed over once, and not behind the reader's back", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    const picture = page.locator("[data-play]"), card = page.locator("#support-groups ul").last();
    const there = () => card.evaluate((e) => new DOMMatrix(getComputedStyle(e).transform).isIdentity);
    await expect(picture).toHaveAttribute("data-play", "wait");
    // On a phone this link is behind the menu.
    await page.locator("a[href='#support-groups']").first().evaluate((link: HTMLElement) => link.click());
    await expect(picture).toHaveAttribute("data-play", "on", { timeout: 15_000 });
    // Left while the card is still on its way: it is there, and nothing moves any more.
    await jump(page, "footer");
    await expect(picture).toHaveAttribute("data-play", "done");
    expect(await there()).toBe(true);
    expect(await page.locator("#support-groups").evaluate((e) => e.getAnimations({ subtree: true }).length)).toBe(0);
    await jump(page, "#support-groups");
    await expect(picture).toHaveAttribute("data-play", "done");
    expect(await there()).toBe(true);
  });

  test("changing the language changes the words, and the fox leans on", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await leans(page);
    // The switch is in the bar, which has left the screen.
    await page.getByRole("button", { name: "हिन्दी" }).dispatchEvent("click");
    await expect(page.locator("#check-title")).toHaveText("हम क्या जाँचते हैं");
    await leans(page);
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
    await marked(page, "contract", "basic_pay", true);
    await marked(page, "contract", "daily_hours", false);
    // The fox leans there as a picture.
    const picture = await page.locator("[data-fox=check]").evaluate((e) => {
      const { backgroundImage, width, height } = getComputedStyle(e, "::before");
      return { shown: backgroundImage.includes("fox-leans"), width: parseFloat(width), height: parseFloat(height) };
    });
    expect(picture.shown).toBe(true);
    expect(Math.min(picture.width, picture.height)).toBeGreaterThan(150);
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

  test("the last screen has a way to the message check, before the button", async ({ page }) => {
    await page.goto("/");
    const links = page.locator("[aria-labelledby='finale-title'] a");
    await expect(links).toHaveText(["Check it first.", "Try now"]);
    await expect(links.first()).toHaveAttribute("href", "/message");
    await expect(page.getByText("Got a message from a recruiter?")).toBeVisible();
  });

  test("the footer leads to a message, a new check and logging in", async ({ page }) => {
    await page.goto("/");
    const footer = page.getByRole("contentinfo");
    for (const [name, href] of [["Check a message", "/message"], ["New check", "/check"], ["Log in", "/login"]]) await expect(footer.getByRole("link", { name })).toHaveAttribute("href", href);
  });

  for (const lang of ["en", "hi"])
    test(`the menu button of the bar is in the window on every phone: ${lang}`, async ({ page }) => {
      test.setTimeout(60_000);
      await page.addInitScript((saved) => localStorage.setItem("samedeal.lang", saved), lang);
      await page.setViewportSize({ width: 320, height: 740 });
      await page.goto("/");
      // The first drawing without a graphics card holds the page up.
      await expect(page.locator("html")).toHaveAttribute("lang", lang, { timeout: 30_000 });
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
