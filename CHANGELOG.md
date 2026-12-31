# Changelog — grandorgue-mcp

## [Unreleased]

- Fix: the Player page shows sheet music and plays it. It could not read any MIDI file, and its music font and player were missing from the build. The app now turns the file into notation itself (rhythm rounded to 32nds or triplets) and no longer loads sounds from the internet.
- Security: `/apps/ensure` refuses app ids that lead out of the repos folder (`..`, a drive or a network path), so it can no longer start scripts from elsewhere.
- Fix: the installed app did not start on a PC without the Visual C++ runtime ("VCRUNTIME140.dll was not found"). The runtime is now linked in (BUG-139).
- Fix: closing the installed app left its server running, which held the port (BUG-136).
- Fix: when another program holds port 11298, the app now says so instead of connecting to that program.
- Fix: `gh` calls ignore inherited `GIT_DIR` and similar variables, which could point them at another repo (BUG-090).

## 0.4.2 - 2026-12-26

- Fix: the Claude Desktop extension did not start (its launch path used a variable Claude Desktop does not expand). The bundle is now started in a clean environment before every release.
- Added: Windows desktop installer, the first on GitHub. The build refuses to ship a backend that does not answer over HTTP and stdio, reports another version, or cannot list MIDI ports.
- Changed: on start the desktop app stops only an old copy of its own backend. It used to stop whatever program held its port, and could ask for administrator rights to do so.
- Fix: after an upgrade from an old installer the desktop app could start a leftover backend and stay offline.
- Fix: diagnostics and capabilities reported version 0.3.0.
- Changed: the installed app's backend port is now 11298 (was 11244, which the forgejo container uses). Registered as `grandorgue-mcp-native`. The installer smoke test config checked the dev port 11010 and now checks 11298.

## 0.4.1 - 2026-12-02

- Fix: GO ignores MIDI ports named after itself; bridge ports renamed to Organ Bridge In/Out with settings migration. Bridge auto-connects. Verified with GO's MIDI event log, panel and audio meter.

## 0.4.0 - 2026-11-30

- 2026-11-30 Stub and fake removal: real organ load/unload/status/download, stop list and MIDI map parsed from the organ definition (organ_def.py), console driven by /api/organ, per-organ .cmb written for GO, Dashboard mock KPIs and unverified catalog counts removed, Marketplace Load wired up, win32midi keystroke injection deleted. See docs/STUB_AUDIT_2026-11-30.md.

- 2026-11-29 MIDI Player black screen fix: alphaTab was handed a container that also held React's
  placeholder node, so loading a file made React remove a node alphaTab had already taken (`removeChild`)
  and the whole page unmounted. alphaTab now gets its own empty node. alphaTab cannot import .mid files,
  so depot files show a clear notice instead of a blank score (local Play/Pause/Stop disabled; Play in GO
  is the playback path). New e2e test loads a depot file and asserts the page survives.

- 2026-11-29 GrandOrgue link fix: GO never listened on the bridge's loopMIDI port because the config
  injector only worked when GO's MIDI input count was 0 and wrote the wrong key layout for GO 3.x, so it
  silently did nothing while the console said MIDI was connected. It now appends a proper enabled winmm
  input device whatever the existing count (idempotent, keeps line endings; unit-tested). /api/status gains
  `midi_input_connected` and `go_midi_input_configured`, and the Dashboard shows a warning (and
  "Connected, GO deaf") when the bridge is up but GO is not listening.

- 2026-11-28 light theme: replaced the invert-filter hack with a real theme. Neutral and accent palettes
  are CSS variables (tailwind.config.js), so every page themes with no component changes; organ keys,
  stops and pipes keep their real colors; alphaTab score colors follow the theme; theme is applied by an
  inline script before first paint. New opt-in WCAG AA audit (`e2e/contrast-audit.spec.ts`) took the
  console from 994 failing text elements (337 of them in the old dark theme) to 0 across 21 pages x 2 themes.

- 2026-11-23 web console pass: grouped, labeled, collapsible sidebar (fixes "/" always highlighted);
  Ctrl+K command palette (pages + Start/Stop GO, MIDI connect, Panic); always-visible Panic button and
  status pills in the top bar; one shared status poll (zustand store) instead of two; Dashboard
  "Get playing" checklist and status cards with live indicators; gold focus rings and reduced-motion
  support; e2e selectors fixed (icon-only sidebar, strict mode) plus palette, sidebar and panic tests.

- 2026-11-23 revival pass: refreshed `uv.lock` (fastmcp 3.4.4 -> 3.4.11, prefab-ui 0.20.2 -> 0.21.1,
  fastapi 0.136 -> 0.165, plus transitive); `.claude-plugin/plugin.json` version aligned to 0.3.0;
  15 new tests (MIDI bridge routing/clamping, response helpers, fleet parsing, last-organ state),
  coverage gate 30 -> 33; AGENTS.md repo rules (LF, single trunk, non-destructive templating).

- assfix 2026-09-08: dialogic `{success, message}` on all tools; `## Examples`
  on `grandorgue_shutdown`; `_error_response()` + module logger; new endpoints
  (`/api/capabilities`, `/api/v1/health`, `/api/llm/discover|models|onboarding`,
  `/api/llm/chat/stream` SSE); MCP prompt `grandorgue_assistant`; frontend via
  backend LLM proxy; fleet `chat-*` testids; onboarding CTA; Tauri
  `backend-status` listener; `just serve|e2e|gates-green|certify`; CI pyright +
  format check; ruff T20; pre-commit Biome hook; docs/ stack + ONBOARDING;
  `skills/`, Antigravity skills, renovate, CHANGELOG; CUA `nav_routes`.

## 0.3.0

- 31 MCP tools (process, MIDI bridge, organ, marketplace, Bach, depot).
- FastAPI REST + WebSocket `/ws` + dual transport (stdio/HTTP).
- React console (`web_sota/`) on :11011, backend on :11010.
- Tauri NSIS desktop wrapper (`native/`).
- CUA smoke + webapp test scaffolding.
