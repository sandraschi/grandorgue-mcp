import { mkdirSync, writeFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

/**
 * WCAG contrast audit of every page in both themes. Opt-in because it walks the
 * whole app: run with  AUDIT=1 bunx playwright test contrast-audit
 * Writes test-results/contrast-audit.json and fails if any visible text is
 * below AA (4.5:1, or 3:1 for large text).
 */
const BASE = "http://localhost:11011";
const THEME_KEY = "grandorgue-light-mode";
const ROUTES = [
  "/",
  "/console",
  "/visualizer",
  "/practice",
  "/midi-player",
  "/record",
  "/mixer",
  "/library",
  "/marketplace",
  "/midi-depot",
  "/combinations",
  "/registrations",
  "/assistant",
  "/inbox",
  "/chat",
  "/apps",
  "/tools",
  "/skills",
  "/logs",
  "/help",
  "/settings",
];

interface Offender {
  route: string;
  theme: string;
  el: string;
  text: string;
  ratio: number;
  fg: string;
  bg: string;
  size: number;
}

test("contrast audit (AUDIT=1)", async ({ page }) => {
  test.skip(!process.env.AUDIT, "set AUDIT=1 to run the contrast audit");
  test.setTimeout(240_000);

  const found: Offender[] = [];
  for (const theme of ["dark", "light"]) {
    await page.goto(BASE);
    await page.evaluate(
      ([k, v]) => localStorage.setItem(k, v),
      [THEME_KEY, theme === "light" ? "1" : "0"],
    );
    for (const route of ROUTES) {
      await page.goto(`${BASE}${route}`);
      await page.waitForTimeout(700);
      const rows = await page.evaluate(() => {
        type RGBA = [number, number, number, number];
        const parse = (s: string): RGBA | null => {
          const m = s.match(/[\d.]+/g);
          if (!m || m.length < 3) return null;
          return [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]];
        };
        const over = (top: RGBA, under: RGBA): RGBA => {
          const a = top[3] + under[3] * (1 - top[3]);
          if (a === 0) return [0, 0, 0, 0];
          const c = (i: number) => (top[i] * top[3] + under[i] * under[3] * (1 - top[3])) / a;
          return [c(0), c(1), c(2), a];
        };
        const lum = ([r, g, b]: RGBA) => {
          const f = (v: number) => {
            const s = v / 255;
            return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
          };
          return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
        };
        const out: Array<{
          el: string;
          text: string;
          ratio: number;
          fg: string;
          bg: string;
          size: number;
        }> = [];
        const seen = new Set<string>();
        for (const el of Array.from(document.body.querySelectorAll<HTMLElement>("*"))) {
          const own = Array.from(el.childNodes)
            .filter((n) => n.nodeType === 3)
            .map((n) => n.textContent?.trim() ?? "")
            .join(" ")
            .trim();
          if (!own) continue;
          const r = el.getBoundingClientRect();
          if (r.width === 0 || r.height === 0) continue;
          const cs = getComputedStyle(el);
          if (cs.visibility === "hidden" || cs.display === "none") continue;
          if ((el as HTMLButtonElement).disabled) continue;
          // effective opacity (disabled/faded UI is exempt)
          let op = 1;
          const chain: HTMLElement[] = [];
          for (let n: HTMLElement | null = el; n; n = n.parentElement) {
            op *= +getComputedStyle(n).opacity;
            chain.push(n);
          }
          if (op < 0.9) continue;
          let bg: RGBA = [0, 0, 0, 0];
          for (const n of chain) {
            const c = parse(getComputedStyle(n).backgroundColor);
            if (c && c[3] > 0) bg = over(bg, c);
            if (bg[3] >= 0.999) break;
          }
          if (bg[3] < 0.999) bg = over(bg, [255, 255, 255, 1]);
          const fgRaw = parse(cs.color);
          if (!fgRaw) continue;
          const fg = over(fgRaw, bg);
          const l1 = lum(fg);
          const l2 = lum(bg);
          const ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
          const size = Number.parseFloat(cs.fontSize);
          const bold = Number.parseInt(cs.fontWeight, 10) >= 700;
          const need = size >= 24 || (size >= 18.66 && bold) ? 3 : 4.5;
          if (ratio >= need) continue;
          const key = `${el.tagName}|${el.className}|${own}`;
          if (seen.has(key)) continue;
          seen.add(key);
          out.push({
            el: `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 90)}`,
            text: own.slice(0, 40),
            ratio: Math.round(ratio * 100) / 100,
            fg: `rgb(${fg.slice(0, 3).map(Math.round).join(",")})`,
            bg: `rgb(${bg.slice(0, 3).map(Math.round).join(",")})`,
            size,
          });
        }
        return out;
      });
      for (const row of rows) found.push({ route, theme, ...row });
    }
  }

  mkdirSync("test-results", { recursive: true });
  writeFileSync("test-results/contrast-audit.json", JSON.stringify(found, null, 2));
  expect(found, `${found.length} contrast failures, see test-results/contrast-audit.json`).toEqual(
    [],
  );
});
