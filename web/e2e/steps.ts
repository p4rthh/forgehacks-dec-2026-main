import { expect, type Page } from "@playwright/test";

/** Opens every folded row, so that what is inside can be read. */
export async function openRows(page: Page) {
  await page.evaluate(() => document.querySelectorAll("main details").forEach((row) => ((row as HTMLDetailsElement).open = true)));
}

/** On a phone the links are behind the menu button. */
export async function followNav(page: Page, name: string) {
  const menu = page.getByRole("button", { name: "Open menu" });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name }).click();
}

/** The wait leads to the result by itself. */
export async function waitForResult(page: Page) {
  await expect(page).toHaveURL(/\/check\/[^/]+\/result$/, { timeout: 15_000 });
  await expect(page.locator("[data-fact]").first()).toBeVisible();
}
