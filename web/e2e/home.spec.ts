import { expect, test } from "@playwright/test";

test.use({ reducedMotion: "reduce" });

test("the home page leads to the form and the example, in both languages", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Ask AI.");
  await expect(page.getByRole("link", { name: "SameDeal" })).toBeVisible();
  await expect(page.getByRole("main").getByRole("link", { name: "Try an example" })).toHaveAttribute("href", "/check?example");

  await page.getByRole("button", { name: "हिन्दी" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("AI से पूछें।");
  const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  expect(content).toBeLessThanOrEqual(screen);

  await page.getByRole("main").getByRole("link", { name: "अभी आज़माएँ" }).first().click();
  await expect(page).toHaveURL("/check");
});

test("the tab icon is the fox", async ({ page, request }) => {
  await page.goto("/check");
  const href = await page.locator('link[rel="icon"]').getAttribute("href");
  const icon = await request.get(href!);
  expect(icon.headers()["content-type"]).toContain("image/svg+xml");
});
