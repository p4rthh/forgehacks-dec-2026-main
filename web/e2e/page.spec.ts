import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { EXAMPLE_TERMS } from "../src/components/home/example-terms";
import { BEATS, searching, Walk } from "../src/fox/story/search";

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

test.describe("the fox that looks for the button, as numbers", () => {
  // From a phone to a wide screen: how far it is from the edge of the window to where it ends, in fox units.
  for (const reach of [1.9, 2.6, 3.8, 4.5]) {
    test(`a foot on the ground stays where it is, from ${reach} units away`, () => {
      const walk = new Walk(reach);
      for (const side of [-1, 1] as const) {
        let down: { x: number; z: number } | null = null, before = walk.foot(side, 0), jump = 0, slip = 0, under = 0;
        for (let t = 0; t < 7; t += 1 / 120) {
          const foot = walk.foot(side, t);
          // Nowhere does it jump, in the air or on the ground.
          jump = Math.max(jump, Math.hypot(foot.x - before.x, foot.y - before.y, foot.z - before.z));
          before = foot;
          under = Math.min(under, foot.y);
          if (foot.y > 0) down = null;
          else {
            down ??= { x: foot.x, z: foot.z };
            slip = Math.max(slip, Math.hypot(foot.x - down.x, foot.z - down.z));
          }
        }
        expect(jump).toBeLessThan(0.12);
        expect(slip).toBeLessThan(1e-9);
        expect(under).toBe(0);
        // It is under the fox in the end.
        expect(Math.abs(walk.foot(side, 7).x)).toBeLessThan(1);
      }
      expect(walk.at(0)).toBeLessThan(-reach - 1);
      expect(walk.at(7)).toBeCloseTo(0, 6);
    });
  }

  test("it points for the first time 4 to 6 seconds after it sets off, and goes on for as long as one stays", () => {
    const walk = new Walk(3.8), up = (t: number) => searching(walk, t, 0).arm.up;
    let first = 0;
    while (first < 10 && up(first) < 0.95) first += 1 / 60;
    expect(first).toBeGreaterThan(4);
    expect(first).toBeLessThan(6);
    // With rests in between that are not all alike.
    const rests: number[] = [];
    for (let t = first, since = 0, was = true; t < 60; t += 1 / 60) {
      const is = up(t) > 0.95;
      if (was && !is) since = t;
      if (!was && is) rests.push(t - since);
      was = is;
    }
    expect(rests.length).toBeGreaterThan(7);
    expect(new Set(rests.map((rest) => rest.toFixed(1))).size).toBeGreaterThan(2);
  });

  test("every number of it is a number, at any moment and wherever the button is", () => {
    const walk = new Walk(3.8), wrong: string[] = [];
    for (const aim of [-0.6, 0, 0.9, Math.PI / 2])
      for (let t = 0; t < BEATS.point + 75; t += 0.05) {
        const { act, glass, gaze, eye, arm, swing } = searching(walk, t, aim);
        for (const [name, value] of [act, glass, gaze, arm, { eye, swing }].flatMap((part) => Object.entries(part))) if (!Number.isFinite(value)) wrong.push(`${name} at ${t.toFixed(2)}`);
      }
    expect(wrong).toEqual([]);
  });
});

test.describe("with motion", () => {
  test.beforeEach(async ({ page }) => {
    test.setTimeout(120_000);
    await page.addInitScript(drawNothing);
  });

  /** To a share of the reading: while the papers stay in place, or as they pass by on a phone. */
  const readTo = (page: Page, share: number) =>
    page.locator("#what-we-check").evaluate((track, share) => {
      const stay = track.getBoundingClientRect().height - track.firstElementChild!.getBoundingClientRect().height;
      const rows = [...track.querySelectorAll("[data-paper=offer] [data-term]")].map((e) => e.getBoundingClientRect().top);
      const from = track.getBoundingClientRect().top + scrollY - (parseFloat(getComputedStyle(track).scrollMarginTop) || 0);
      window.scrollTo({ top: from + share * (stay > 2 ? stay : rows[rows.length - 1] - rows[0]), behavior: "instant" });
    }, share);
  const litIs = (page: Page, test: (n: number) => boolean) => expect.poll(async () => test(await lit(page)), { timeout: 30_000 }).toBe(true);
  /** The number of lines that are lit once it no longer changes. */
  const settled = async (page: Page) => {
    let before = -1;
    await expect.poll(async () => { const same = before === (before = await lit(page)); return same; }, { intervals: [400], timeout: 30_000 }).toBe(true);
    return before;
  };

  test("a link lands where the reading starts, and nothing is read until one scrolls", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await expect(page.getByRole("heading", { name: "What we check" })).toBeInViewport();
    await page.waitForTimeout(2_000);
    expect(await lit(page)).toBe(0);
  });

  test("the reading follows the scroll: it stops half-way, goes back, and is whole at the end", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await readTo(page, 0.6);
    await litIs(page, (n) => n > 0);
    const half = await settled(page);
    expect(half).toBeLessThan(lines);
    // Nobody scrolls: nothing goes on by itself.
    await page.waitForTimeout(1_500);
    expect(await lit(page)).toBe(half);
    await expect(page.locator("[data-read]")).toHaveCount(0);

    await readTo(page, 0.25);
    await litIs(page, (n) => n > 0 && n < half);
    await readTo(page, 0);
    await litIs(page, (n) => n === 0);

    await readTo(page, 0.95);
    if (page.viewportSize()!.width <= 1024) await readTo(page, 1.1);
    await expect(page.locator("[data-read]")).toHaveCount(1, { timeout: 30_000 });
    expect(await lit(page)).toBe(lines);
    await marked(page, "contract", "basic_pay", true);
    await marked(page, "contract", "daily_hours", false);
    // Still in the window, whole.
    await expect(page.locator('[data-paper="contract"]')).toBeInViewport({ ratio: 0.5 });
  });

  test("one big step of the scroll is read as one flowing move, not in one go", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await page.waitForTimeout(1_500);
    // How many lines are lit, frame by frame, after the page was moved at once.
    const seen = await page.evaluate(async () => {
      const track = document.querySelector("#what-we-check")!, screen = track.firstElementChild!, counts = new Set<number>();
      const stay = track.getBoundingClientRect().height - screen.getBoundingClientRect().height;
      if (stay < 2) return null;
      window.scrollBy({ top: 0.93 * stay, behavior: "instant" });
      for (let i = 0; i < 400 && !document.querySelector("[data-read]"); i++) {
        await new Promise(requestAnimationFrame);
        counts.add(document.querySelectorAll("[data-term][data-lit]").length);
      }
      return [...counts];
    });
    // On a phone the lines pass under a light that stands still.
    if (!seen) return;
    expect(seen.length).toBeGreaterThan(6);
    expect(seen).toEqual([...seen].sort((a, b) => a - b));
  });

  test("flicked past, every line is finished at once and stays so", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await readTo(page, 0.3);
    await litIs(page, (n) => n > 0);
    // Counted in the page, a few frames after the flick.
    const after = await page.evaluate(async () => {
      const groups = document.querySelector("#support-groups")!;
      window.scrollTo({ top: groups.getBoundingClientRect().top + scrollY, behavior: "instant" });
      for (let i = 0; i < 4; i++) await new Promise(requestAnimationFrame);
      return document.querySelectorAll("[data-term][data-lit]").length;
    });
    expect(after).toBe(lines);
    await expect(page.locator("[data-read]")).toHaveCount(1, { timeout: 30_000 });
  });

  test("a link past the papers finds them finished, and scrolling back up un-reads them", async ({ page }) => {
    await page.goto("/#support-groups");
    await ready(page);
    await litIs(page, (n) => n === lines);
    await readTo(page, 0.5);
    await litIs(page, (n) => n > 0 && n < lines);
  });

  test("in a low window the papers are not held, and are read all the same", async ({ page }) => {
    await page.setViewportSize({ width: page.viewportSize()!.width, height: 600 });
    await page.goto("/#what-we-check");
    await ready(page);
    const [track, screen] = await page.locator("#what-we-check").evaluate((e) => [e.getBoundingClientRect().height, e.firstElementChild!.getBoundingClientRect().height]);
    expect(Math.abs(track - screen)).toBeLessThan(2);
    await page.waitForTimeout(1_000);
    expect(await lit(page)).toBe(0);
    await readTo(page, 0.5);
    await litIs(page, (n) => n > 0 && n < lines);
    await readTo(page, 1.2);
    await litIs(page, (n) => n === lines);
  });

  test("with large letters the last line is in the window when it is read", async ({ page }) => {
    if (page.viewportSize()!.width <= 1024) return;
    await page.setViewportSize({ width: 1280, height: 660 });
    await page.goto("/#what-we-check");
    await ready(page);
    await page.addStyleTag({ content: "[data-term] { min-height: 3.4rem !important; }" });
    await page.waitForTimeout(500);
    const taller = await page.locator("[data-screen]").evaluate((e) => (e as HTMLElement).offsetHeight - innerHeight);
    expect(taller).toBeGreaterThan(20);
    // What hangs over goes by first, then the papers stay.
    await page.locator("#what-we-check").evaluate((track: HTMLElement, by) => {
      const stay = track.offsetHeight - (track.firstElementChild as HTMLElement).offsetHeight;
      window.scrollTo({ top: track.getBoundingClientRect().top + scrollY + by + 0.95 * stay, behavior: "instant" });
    }, taller);
    await expect(page.locator("[data-read]")).toHaveCount(1, { timeout: 15_000 });
    await expect(page.locator('[data-paper="contract"] [data-term]').last()).toBeInViewport({ ratio: 1 });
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

  test("changing the language half-way changes the words and keeps the place", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await readTo(page, 0.5);
    await litIs(page, (n) => n > 0);
    // The switch is in the bar, which has left the screen.
    await page.getByRole("button", { name: "हिन्दी" }).dispatchEvent("click");
    await expect(page.locator("#check-title")).toHaveText("हम क्या जाँचते हैं");
    const now = await settled(page);
    expect(now).toBeGreaterThan(0);
    expect(now).toBeLessThan(lines);
  });

  test("the last button works while the fox is there", async ({ page }) => {
    await page.goto("/#what-we-check");
    await ready(page);
    await jump(page, "footer");
    // The picture is only for where nothing can move.
    await expect(page.locator("[data-fox=end] img")).toBeHidden();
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
    // The fox points at the button all the same: a picture, beside it or below it, and never over it.
    const fox = page.locator("[data-fox=end] img");
    await fox.scrollIntoViewIfNeeded();
    await expect(fox).toBeVisible();
    await expect.poll(() => fox.evaluate((e: HTMLImageElement) => e.complete && e.naturalWidth)).toBeGreaterThan(400);
    const [own, button] = [(await fox.boundingBox())!, (await page.locator("[data-goal]").boundingBox())!];
    expect(own.x + own.width <= button.x || own.y >= button.y + button.height).toBe(true);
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
