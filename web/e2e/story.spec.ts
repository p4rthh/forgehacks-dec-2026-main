import { expect, test, type Page } from "@playwright/test";
import { acting, sees } from "../src/fox/story/acting";
import { FEE, FROM, KNOWS, PAY, TAKES_OUT, TICK, TO, TOUCHES } from "../src/fox/story/script";

// What the scroll story does to the page. The pictures are checked by eye; drawing them in software here would only
// make the clock crawl, so nothing is drawn.
const drawNothing = () => {
  for (const name of ["drawElements", "drawArrays", "drawElementsInstanced", "drawArraysInstanced"] as const) WebGL2RenderingContext.prototype[name] = () => {};
};
const noWebGL = () => {
  const get = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, ...rest: unknown[]) {
    return kind.startsWith("webgl") ? null : (get as (...a: unknown[]) => unknown).call(this, kind, ...rest);
  } as typeof get;
};

/** On a busy machine the attack takes longer than the page waits for it. That it does not wait for ever has a test of its own. */
const patient = () => {
  const later = window.setTimeout.bind(window);
  window.setTimeout = ((run: TimerHandler, ms?: number, ...rest: unknown[]) => (ms === 4200 ? 0 : later(run, ms, ...rest))) as typeof window.setTimeout;
};

const broken = "[data-broken] h1";
const now = "#how-it-works [data-now]";
/** One part of the big phone that plays, not of the still pictures. */
const live = (name: string) => `[data-part="${name}"]:not(#how-it-works *)`;
const held = "[data-hold]";
/** How far the first screen has moved from its place. */
const hero = (page: Page) => page.locator("h1").evaluate((h) => Math.round(h.closest("section")!.parentElement!.getBoundingClientRect().top) + 0);
const ready = (page: Page) => page.waitForSelector("canvas[data-ready]", { state: "attached", timeout: 60_000 });
const scrollTo = (page: Page, share: number) =>
  page.evaluate(async (to) => {
    const from = scrollY, end = to * (document.documentElement.scrollHeight - innerHeight);
    for (let i = 1; i <= 30; i++) {
      window.scrollTo({ top: from + ((end - from) * i) / 30, behavior: "instant" });
      await new Promise(requestAnimationFrame);
    }
  }, share);
const top = (page: Page) => page.evaluate(() => Math.round(scrollY));
/** Where the steps begin. */
const stepsTop = (page: Page) => page.locator("#how-it-works").evaluate((e) => Math.round(e.getBoundingClientRect().top + scrollY));
/** To the middle of a step, at the pace of a hand. */
const toStep = (page: Page, step: number) =>
  page.locator("#how-it-works").evaluate(async (section, k) => {
    const from = scrollY, begins = section.getBoundingClientRect().top + scrollY;
    const end = begins + ((section.clientHeight - innerHeight) * (k + 0.5)) / 3;
    for (let i = 1; i <= 20; i++) {
      window.scrollTo({ top: from + ((end - from) * i) / 20, behavior: "instant" });
      await new Promise(requestAnimationFrame);
    }
  }, step);
const isNow = (page: Page, step: number) => expect(page.locator(now)).toHaveAttribute("data-step", `${step}`, { timeout: 15_000 });
const shows = (page: Page, name: string, seen: boolean) =>
  expect.poll(() => page.locator(live(name)).evaluate((e) => +getComputedStyle(e).opacity > 0.9), { timeout: 20_000 }).toBe(seen);
/** Straight to the first step, by the address. */
const atSteps = async (page: Page) => {
  await page.goto("/#how-it-works");
  await ready(page);
};
/** Up to where the page has begun to move by itself. */
const gliding = async (page: Page) => {
  await page.goto("/");
  await ready(page);
  await page.mouse.move(300, 300);
  await page.mouse.wheel(0, 1500);
  await expect(page.locator(held)).toHaveCount(0, { timeout: 30_000 });
  const from = await top(page);
  await expect.poll(() => top(page), { intervals: [30] }).toBeGreaterThan(from + 40);
};
const staysPut = async (page: Page) => {
  const before = await top(page);
  await page.waitForTimeout(900);
  expect(await top(page)).toBe(before);
};

test.describe("with motion", () => {
  test.beforeEach(async ({ page }) => {
    test.setTimeout(120_000);
    await page.addInitScript(drawNothing);
  });
  test.describe("the attack and the glide", () => {
    test.beforeEach(({ page }) => page.addInitScript(patient));


    test("a hard flick from the top still plays the whole attack, then lets the page go", async ({ page }) => {
      await page.goto("/");
      await ready(page);
      await expect(page.locator(held)).toHaveCount(1);
      await expect(page.locator(broken)).toHaveCount(0);
      await page.mouse.move(300, 300);
      const began = Date.now();
      for (let i = 0; i < 12; i++) await page.mouse.wheel(0, 1500);
      await expect(page.locator(broken)).toHaveCount(1);
      // Broken or not, it can be read aloud and the buttons work.
      await expect(page.getByRole("heading", { level: 1 })).toContainText("Ask AI.");
      await page.getByRole("main").getByRole("link", { name: "Try an example" }).click({ trial: true });
      // Wheel, keys and scrollbar all come to rest on the first screen.
      await page.keyboard.press("End");
      await page.evaluate(() => window.scrollTo({ top: 1e6, behavior: "instant" }));
      expect(await hero(page)).toBe(0);
      const width = await page.evaluate(() => document.documentElement.clientWidth);
      await expect(page.locator(held)).toHaveCount(0, { timeout: 30_000 });
      expect(Date.now() - began).toBeGreaterThan(2_400);
      expect(await page.evaluate(() => document.documentElement.clientWidth)).toBe(width);
      // Then the page goes down after the fox, by itself, and stops at the first step.
      const steps = await stepsTop(page);
      await expect.poll(() => top(page), { timeout: 15_000 }).toBe(steps);
      await isNow(page, 0);
      await staysPut(page);
    });

    test("pushing on during the glide does not throw anyone past the first step", async ({ page }) => {
      await gliding(page);
      const steps = await stepsTop(page);
      await expect
        .poll(async () => {
          const at = await top(page);
          if (at < steps) await page.mouse.wheel(0, 900);
          return at;
        }, { timeout: 15_000, intervals: [60] })
        .toBeGreaterThanOrEqual(steps);
      expect(await top(page)).toBe(steps);
      await staysPut(page);
      // And a moment later the wheel is the reader's again.
      await page.waitForTimeout(1_500);
      await page.mouse.wheel(0, 200);
      await expect.poll(() => top(page)).toBeGreaterThan(steps);
    });

    test("a push that is still going on as the glide ends is swallowed, a new one is not", async ({ page }) => {
      await gliding(page);
      // Asked inside the page, so that a slow machine cannot put a pause into the push.
      const swallowed = (steps: number) =>
        page.evaluate(async (steps) => {
          const push = () => !window.dispatchEvent(new WheelEvent("wheel", { deltaY: 900, cancelable: true }));
          while (scrollY < steps) await new Promise(requestAnimationFrame);
          return [push(), push()];
        }, steps);
      const steps = await stepsTop(page);
      expect(await swallowed(steps)).toEqual([true, true]);
      await page.waitForTimeout(1_500);
      expect(await swallowed(steps)).toEqual([false, false]);
    });

    const takes: Record<string, (page: Page) => Promise<unknown>> = {
      "scrolling up": (page) => page.mouse.wheel(0, -60),
      "a key": (page) => page.keyboard.press("Shift"),
      "a click": (page) => page.mouse.click(4, 500),
      "a finger": (page) => page.evaluate(() => window.dispatchEvent(new Event("touchstart"))),
    };
    for (const [what, take] of Object.entries(takes))
      test(`${what} during the glide hands the page back at once`, async ({ page }) => {
        await gliding(page);
        await take(page);
        await page.waitForTimeout(250);
        expect(await top(page)).toBeLessThan((await stepsTop(page)) - 20);
        await staysPut(page);
      });

    test("back at the top the headline is whole, and the attack is ready to play again", async ({ page }) => {
      await page.goto("/");
      await ready(page);
      await scrollTo(page, 1);
      await expect(page.locator(held)).toHaveCount(0, { timeout: 30_000 });
      // The page is on its way down by itself: a hand on it stops that.
      await page.keyboard.press("Shift");
      await scrollTo(page, 0);
      await expect(page.locator(broken)).toHaveCount(0, { timeout: 20_000 });
      await expect(page.locator(held)).toHaveCount(1);
      await expect(page.getByRole("heading", { level: 1 })).toHaveCSS("opacity", "1");
      await scrollTo(page, 1);
      await expect(page.locator(broken)).toHaveCount(1);
    });
  });

  test("the page is let go even if the fox stops being drawn", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    await page.evaluate(() => {
      window.requestAnimationFrame = () => 0;
      window.scrollTo({ top: 1e6, behavior: "instant" });
    });
    await expect(page.locator(held)).toHaveCount(0, { timeout: 8_000 });
  });

  test("the link in the bar goes straight to the first step", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    // Narrow screens have no such link in their bar.
    if (page.viewportSize()!.width <= 1024) return;
    await page.getByRole("banner").getByRole("link", { name: "How it works" }).click();
    await expect(page.locator(held)).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "How it works" })).toBeInViewport();
    const steps = await stepsTop(page);
    await expect.poll(() => top(page)).toBe(steps);
    await isNow(page, 0);
    await staysPut(page);
  });

  test("a link from elsewhere lands on the first step, and nothing moves the page", async ({ page }) => {
    await atSteps(page);
    await expect(page.locator(held)).toHaveCount(0);
    expect(await top(page)).toBe(await stepsTop(page));
    await staysPut(page);
    await isNow(page, 0);
  });

  test("the screen stays while the scroll goes through the steps, and each plays to its end", async ({ page }) => {
    await atSteps(page);
    const title = page.locator("#how-title"), y = async () => Math.round((await title.boundingBox())!.y), first = await y();
    await shows(page, "bubble", true);
    for (const [step, part] of [[1, "tick"], [2, "feeIs"]] as const) {
      await toStep(page, step);
      await isNow(page, step);
      await shows(page, part, true);
      expect(await y()).toBe(first);
    }
    // Then the page goes on as usual.
    await scrollTo(page, 1);
    expect(await page.locator("#how-it-works").evaluate((e) => e.getBoundingClientRect().bottom <= innerHeight + 1)).toBe(true);
    await isNow(page, 2);
  });

  test("a step left early is finished and the next one plays; scrolled back, the earlier one is there again", async ({ page }) => {
    await atSteps(page);
    await toStep(page, 2);
    await isNow(page, 2);
    await shows(page, "feeIs", true);
    await toStep(page, 0);
    await isNow(page, 0);
    await shows(page, "feeIs", false);
    await shows(page, "bubble", true);
    await toStep(page, 1);
    await shows(page, "tick", true);
  });

  test("switching language half-way keeps the step and changes the words, in the phone too", async ({ page }) => {
    await atSteps(page);
    await toStep(page, 1);
    // The switch is in the bar, which has left the screen.
    await page.getByRole("button", { name: "हिन्दी" }).dispatchEvent("click");
    await expect(page.locator("#how-title")).toContainText("यह कैसे काम करता है");
    await expect(page.locator(live("feeWas"))).toContainText("कोई फ़ीस नहीं");
    await isNow(page, 1);
    await toStep(page, 2);
    await shows(page, "feeIs", true);
  });
});

test.describe("where the fox looks", () => {
  const moments = (from: number, to: number) => Array.from({ length: Math.round((to - from) / 0.05) + 1 }, (_, i) => from + i * 0.05);

  test("at its own phone, but for the light in the third step", () => {
    for (const t of [...moments(0, FROM[2] + 0.4), ...moments(KNOWS.down, TO[2])]) expect(sees(t), `at ${t}`).toBeNull();
    for (const { from, to, y } of [PAY, FEE]) for (const t of moments(from, to)) expect(sees(t)?.y, `at ${t}`).toBe(y);
    // The double take: down at its own phone between the two.
    expect(moments(PAY.to, FEE.from).some((t) => acting(t).reads > 0.99)).toBe(true);
    for (const t of [...moments(TAKES_OUT.to, FROM[2]), KNOWS.smirk, ...TO]) expect(acting(t).reads, `at ${t}`).toBeCloseTo(1);
  });

  test("every touch on the big phone is the paw's on the small one, and the eyes are on it", () => {
    const paw = (t: number) => Math.max(acting(t).tapR, acting(t).pull);
    for (const { at } of TOUCHES) {
      expect(Math.max(...moments(at, at + 0.2).map(paw))).toBeGreaterThan(0.5);
      expect(acting(at).reads).toBeCloseTo(1);
    }
    expect(paw(TICK)).toBeCloseTo(0);
  });
});

test.describe("on a clock turned by hand", () => {
  const turned = () => {
    let now = 0, id = 0, draws = 0;
    const waiting = new Map<number, FrameRequestCallback>();
    window.requestAnimationFrame = (run) => (waiting.set(++id, run), id);
    window.cancelAnimationFrame = (which) => void waiting.delete(which);
    performance.now = () => now;
    for (const name of ["drawElements", "drawArrays", "drawElementsInstanced", "drawArraysInstanced"] as const) WebGL2RenderingContext.prototype[name] = () => void draws++;
    /** Lets this much time go by, and says how many things the last frame drew. */
    Object.assign(window, {
      pass(seconds: number) {
        for (let left = seconds; left > 0; left -= 0.05) {
          draws = 0;
          now += 50;
          const all = [...waiting.values()];
          waiting.clear();
          all.forEach((run) => run(now));
        }
        return draws;
      },
    });
  };
  const pass = (page: Page, seconds: number) => page.evaluate((s) => (window as unknown as { pass(s: number): number }).pass(s), seconds);
  test.slow();
  test.beforeEach(({ page }) => page.addInitScript(turned));

  test("a reader who stays on a step for minutes still has a living fox", async ({ page }) => {
    await atSteps(page);
    // Whatever goes wrong in a frame is thrown here.
    for (let i = 0; i < 10; i++) expect(await pass(page, 15)).toBeGreaterThan(10);
  });

  test("sent from the steps straight back to the top, the fox has put everything away", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    const before = await pass(page, 0.3);
    // On a phone the bar has no room for this link, so it is not there to be tapped.
    await page.locator("a[href='#how-it-works']").first().evaluate((link: HTMLElement) => link.click());
    expect(await pass(page, 3)).not.toBe(before);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    expect(await pass(page, 0.3)).toBe(before);
  });
});

test.describe("without motion or 3D", () => {
  /** Three pictures under three names, each showing how its step ends, and a page that only moves when it is moved. */
  const complete = async (page: Page) => {
    await expect(page.locator("[data-still]")).toHaveCount(1);
    await expect(page.locator(broken)).toHaveCount(0);
    await expect(page.locator(held)).toHaveCount(0);
    await expect(page.locator(live("feeIs"))).toBeHidden();
    const steps = page.locator("#how-it-works [data-step]");
    for (const [step, name, part] of [[0, "Add the offer", "bubble"], [1, "Add the contract", "tick"], [2, "See what changed", "feeIs"]] as const) {
      const one = steps.nth(step);
      await one.scrollIntoViewIfNeeded();
      await expect(one.getByRole("heading", { name })).toBeVisible();
      await expect(one.locator(`[data-part="${part}"]`)).toBeVisible();
      await expect(one.locator(`[data-part="${part}"]`)).toHaveCSS("opacity", "1");
    }
    await staysPut(page);
  };

  test("reduced motion: nothing breaks, nothing glides, and each step has its picture", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    await complete(page);
  });

  test("the fox fails while it is being made: the still pictures are there", async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(document.fonts, "ready", { get: () => Promise.reject(new Error("gone")) }));
    await page.goto("/");
    await expect(page.locator("[data-still]")).toHaveCount(1, { timeout: 25_000 });
    await complete(page);
  });

  test("no WebGL: the page is just as complete, with no empty stretch", async ({ page }) => {
    await page.addInitScript(noWebGL);
    await page.goto("/");
    await complete(page);
  });
});
