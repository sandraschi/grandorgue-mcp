import colors from "tailwindcss/colors";
import plugin from "tailwindcss/plugin";

/**
 * Theming: every neutral and accent palette the UI uses is routed through CSS
 * variables, so a theme is just a different set of channel values. Dark is the
 * default (:root); html.light swaps each shade for its mirror (50<->950,
 * 100<->900 ...), which turns "dark surface + light text" into "light surface
 * + dark text" with no component changes. Semantic tokens and the organ gold
 * get hand-tuned light values so contrast stays above WCAG AA.
 */
const PALETTES = ["zinc", "slate", "gray", "red", "amber", "green", "blue", "cyan"];
const SHADES = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950];

const hexToChannels = (hex) => {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => Number.parseInt(h.slice(i, i + 2), 16)).join(" ");
};

// Text gets its own variables: muted text must clear WCAG AA (4.5:1) on the
// surfaces it actually sits on, which the plain mirror/identity mapping does not.
const NEUTRALS = new Set(["zinc", "slate", "gray"]);
const darkText = (name, shade) => {
  if (NEUTRALS.has(name)) {
    if (shade === 500) return "146 146 155";
    if (shade === 600) return "130 130 140";
  }
  return hexToChannels(colors[name][shade]);
};
const lightText = (name, shade) => {
  if (NEUTRALS.has(name)) {
    const m = { 500: "98 98 107", 600: "106 106 116", 700: "122 122 132" };
    if (m[shade]) return m[shade];
  } else if (shade <= 300) {
    return hexToChannels(colors[name][900]);
  } else if (shade <= 600) {
    return hexToChannels(colors[name][800]);
  }
  return hexToChannels(colors[name][1000 - shade]);
};

const paletteColors = {};
const textColors = {};
const darkVars = {};
const lightVars = {};
for (const name of PALETTES) {
  paletteColors[name] = {};
  textColors[name] = {};
  for (const shade of SHADES) {
    const v = `--c-${name}-${shade}`;
    paletteColors[name][shade] = `rgb(var(${v}) / <alpha-value>)`;
    darkVars[v] = hexToChannels(colors[name][shade]);
    lightVars[v] = hexToChannels(colors[name][1000 - shade]);
    const tx = `--tx-${name}-${shade}`;
    textColors[name][shade] = `rgb(var(${tx}) / <alpha-value>)`;
    darkVars[tx] = darkText(name, shade);
    lightVars[tx] = lightText(name, shade);
  }
}

// Semantic tokens: [dark, light] as space-separated RGB channels.
const SEMANTIC = {
  background: ["8 10 15", "250 250 250"],
  foreground: ["240 246 252", "24 24 27"],
  card: ["13 17 23", "255 255 255"],
  border: ["48 54 61", "212 212 216"],
  muted: ["22 27 34", "244 244 245"],
  "muted-foreground": ["139 148 158", "82 82 91"],
  "gh-green": ["34 197 94", "22 101 52"],
  gold: ["201 168 76", "110 79 6"],
};
for (const [k, [d, l]] of Object.entries(SEMANTIC)) {
  darkVars[`--t-${k}`] = d;
  lightVars[`--t-${k}`] = l;
}
const tok = (k) => `rgb(var(--t-${k}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      textColor: textColors,
      colors: {
        ...paletteColors,
        // Apps hub token aliases (APPS_PAGE_STANDARD.md).
        background: tok("background"),
        foreground: tok("foreground"),
        card: tok("card"),
        border: tok("border"),
        muted: tok("muted"),
        "muted-foreground": tok("muted-foreground"),
        "gh-green": tok("gh-green"),
        // shadcn-shaped tokens used by vendored Logs/Chat pages.
        primary: tok("gold"),
        "primary-foreground": tok("background"),
        secondary: "rgb(var(--c-zinc-800) / <alpha-value>)",
        "secondary-foreground": tok("foreground"),
        destructive: "#ef4444",
        ring: tok("gold"),
        organ: {
          gold: tok("gold"),
          // Instrument parts keep their real-world colors in both themes.
          wood: "#5c3a21",
          ivory: "#f5f0e8",
          stop: "#8b0000",
          pipe: "#c0c0c0",
        },
      },
      fontFamily: {
        stop: ['"Times New Roman"', "serif"],
      },
    },
  },
  plugins: [
    plugin(({ addBase }) => {
      addBase({
        ":root": darkVars,
        "html.light": lightVars,
      });
    }),
  ],
};
