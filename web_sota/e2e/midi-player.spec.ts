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

test("draws and plays the notation with the bundled font and sounds", async ({ page }) => {
  const outside: string[] = [];
  const problems: string[] = [];
  page.on("request", (r) => {
    if (!/^(https?:\/\/(localhost|127\.0\.0\.1)[:/]|data:|blob:)/.test(r.url()))
      outside.push(r.url());
  });
  page.on("console", (m) => {
    if (/alphatab/i.test(m.text()) && m.type() === "error") problems.push(m.text());
  });
  const json = (body: object, status = 200) => ({
    status,
    headers: { "access-control-allow-origin": "*" },
    json: body,
  });
  await page.route("**/api/midi-depot", (r) =>
    r.fulfill(
      json({ files: ["two.mid", "bad.mid"].map((name) => ({ name, size_bytes: 1, modified: 0 })) }),
    ),
  );
  const tex =
    '\\track "1"\n\\staff {score} \\instrument 19 \\clef treble\n\\ts 4 4 C5.4 D5.4 E5.4 F5.4\n' +
    '\\track "2"\n\\staff {score} \\instrument 19 \\clef bass\n\\ts 4 4 C3.1';
  await page.route("**/api/midi-depot/two.mid/score", (r) =>
    r.fulfill(json({ success: true, tex })),
  );
  await page.route("**/api/midi-depot/bad.mid/score", (r) =>
    r.fulfill(json({ success: false }, 422)),
  );

  await page.goto("/");
  await page.getByRole("link", { name: "Player", exact: true }).click();
  await page.getByRole("button", { name: "two.mid" }).click();
  // Note heads, clefs and rests are text in the music font; two staves have two clefs.
  await expect(page.locator("[data-testid=score-viewport] svg text").first()).toBeVisible();
  await expect(page.getByText("two.mid").first()).toBeVisible();

  const play = page.getByRole("button", { name: "Play", exact: true });
  await expect(play).toBeEnabled();
  await play.click();
  await expect(page.getByRole("button", { name: "Pause" })).toBeEnabled();

  await page.getByRole("button", { name: "bad.mid" }).click();
  await expect(page.getByTestId("preview-note")).toBeVisible();
  expect(problems).toEqual([]);
  expect(outside).toEqual([]);
});
