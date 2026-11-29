import { expect, test } from "@playwright/test";

test("midi player survives loading a depot file", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto("/midi-player");
  await expect(page.getByTestId("player-page")).toBeVisible();

  const loaded = await page
    .getByText("Load from depot")
    .waitFor({ timeout: 5000 })
    .then(() => true)
    .catch(() => false);
  test.skip(!loaded, "no MIDI files in the depot of this environment");

  await page
    .locator("button", { hasText: /\.mid$/ })
    .first()
    .click();

  // Either a score renders or the page explains why it cannot; it must never go black.
  await expect(
    page.getByTestId("preview-note").or(page.locator("[data-testid=score-viewport] svg").first()),
  ).toBeAttached({
    timeout: 8000,
  });
  await expect(page.getByRole("heading", { name: "MIDI Player" })).toBeVisible();
  expect(errors).toEqual([]);
});
