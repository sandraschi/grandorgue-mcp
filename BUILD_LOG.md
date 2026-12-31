# Build Log

## 2026-12-31 - v0.4.2 rebuilt again with the Player fix (local, not released)

Built from main at `89c6ef2`: `dist/GrandOrgue MCP_0.4.2_x64-setup-local-20261231-player.exe` (31.9 MB, sha256
prefix `68512a563d83`). The released `dist/grandorgue-mcp-0.4.2-setup.exe` (`10519d2e7cf0`) was kept.

| Problem | Fix |
|---------|-----|
| The Player drew nothing: alphaTab cannot import MIDI. | `midi_notation.py` turns the file into alphaTex. |
| Its music font was missing from the build, and the sounds came from a CDN. | Imported as assets. |
| Its synthesizer never started: Vite did not bundle the worker, without an error. | Small plugin in `vite.config.ts`; it stops the build when alphaTab changes that line. |

Checked: frozen backend smoke (35 tools, HTTP and stdio) and its `/score` route with three real pieces, a
damaged file and a missing one; the built page in a headless browser. All 197 readable files of the depot give a
score that alphaTab loads with full bars; 11 are damaged. Installed on Goliath: the Player draws and plays
`fugue2.mid`, shows the note for a damaged file, loads nothing from outside, and the app closes cleanly. Not
checked: the sound by ear.

Note: the installed app reads `%APPDATA%\GrandOrgue-mcp\midi_depot`, which is empty on Goliath. The check used
`MIDI_DEPOT_DIR` to point it at the depot of the repo.

## 2026-12-31 - v0.4.2 rebuilt (local, not released)

Built from main at `db49fd8`, in a clean clone, and installed on Goliath over 0.3.0. It still says
0.4.2, but it is not the installer on GitHub (sha256 prefix here `cd4f25b3562d`, 33.4 MB).

Checked: frozen backend 0.4.2 with 35 tools, HTTP and stdio; the installed app's backend listens on
127.0.0.1:11298 from the installed folder and the pages open over DevTools. `POST /api/apps/ensure` with id `../x` is refused. Closing the window left no
process after at most 0.9 s, 3 of 3. No `VCRUNTIME140.dll` in the shell. Not run: the CUA script,
uninstall, a clean PC, playing an organ.

Known fault (fixed in the build above): the Player page cannot draw sheet music in the installed app. alphaTab does not find
its music font, because the build does not include it ("Loading Failed, rendering cannot start").

Note: an installer started from inside the Claude desktop app writes to that app's private copy of
`%LOCALAPPDATA%`. Install from a normal terminal.

## 2026-12-26 - v0.4.2

Result: built and smoke-tested. `dist/grandorgue-mcp-0.4.2-setup.exe` (31 MB, sha256 prefix
`10519d2e7cf0`), `dist/grandorgue-mcp-0.4.2.mcpb` (84 KB), `dist/install.ps1`. First installer
released on GitHub.

| Problem | Fix |
|---------|-----|
| No check of the frozen backend before bundling. | `native/build.ps1` starts it: `/health`, version, MIDI outputs, stdio handshake. |
| `free_port` killed whatever program held the port and could ask for admin rights. | Only `grandorgue-mcp-backend.exe` by name. |
| CUA run 1: backend not reachable. Upgrading over 0.3.0 left a June backend exe beside the shell, and `backend.rs` tried that path first (`Failed to load Python DLL`). | Only `resources/` is searched. TAURI_PRODUCTION_PITFALLS.md row 19. |
| Backend output was discarded, so a crash on start was invisible. | Written to `backend-spawn.log`. This showed the row above. |
| CUA script v13, no request log. | v18 and `GET /api/v1/request-log`. |

Checklist deviation: the CSP is unset (`null`), so nothing is blocked, but nothing is restricted either.

Verification: `.mcpb` from a clean unpack `STDIO OK, 35 tools`; frozen backend 0.4.2, 35 tools, MIDI
ports listed; CUA on the shipped installer as an upgrade over 0.3.0: 12/12, 21 pages, 509 backend
requests. No organ was played in this test.

## 2026-10-06 - NSIS rebuild after dead-spawn-path fix

Result: `dist/GrandOrgue MCP_0.3.0_x64-setup.exe` (30.7 MiB). Frozen backend smoke test on the
operator port: listens on 11244, `GET /health` and `GET /api/apps` return 200, no red flags in stderr.
Not run: CUA install/launch/uninstall smoke test. `native/build.ps1` has no frozen-binary smoke step.

Fixed before building:

| Problem | Fix |
|---------|-----|
| `main.rs` had its own `start_backend` (spawned with `--http --port 11010`, no port freeing, no health poll); `backend.rs::spawn_backend` was dead code. | `start_backend` calls `spawn_backend`; child killed on `Exit` and `ExitRequested`. |
| Operator used the dev backend port 11010. | Operator port 11244 (claimed as `grandorgue-mcp-native`). |
| `free_port` was one `taskkill` by port plus a 500 ms sleep. | Multi-layer kill, self-PID excluded, polls up to 240 s. |
| Backend reads `PORT`/`HOST`, not `MCP_PORT`; spawn set only `MCP_PORT`. | Spawn also sets `PORT` and `HOST`. |
| Frontend `API_BASE = ""` and about 40 raw `fetch("/api/...")` calls: in the Tauri webview these hit `tauri://localhost`, so the UI could never reach its backend. WebSockets used `location.host` or hardcoded `ws://127.0.0.1:11010`. | `API_BASE` from `VITE_API_BASE` (baked by `native/build.ps1`); `main.tsx` fetch shim prefixes root-relative `/api`, `/health`, `/mcp`; WebSockets use `wsOrigin()`. |
| `web_sota/biome.json` used `"preset": "recommended"`, rejected by Biome 2.4, so the pre-commit gate failed on every commit. | `"recommended": true`. |

## Build Failure - 2026-08-26 14:39:56

### Build FAILED (exit 1)
```njust.exe : Set-Location 'D:\Dev\repos\grandorgue-mcp\native'
At C:\Users\sandr\.gemini\antigravity\brain\be84629a-7705-4f3a-898a-e5f3e12f7306\scratch\build_15_repos.ps1:127 char:20
+     $buildOutput = & just build-native 2>&1
+                    ~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (Set-Location 'D...gue-mcp\native':String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError

$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
.\build.ps1
.\build.ps1 : The term '.\build.ps1' is not recognized as the name of a cmdlet, function, script file, or operable
program. Check the spelling of the name, or if a path was included, verify that the path is correct and try again.
At line:1 char:1
+ .\build.ps1
+ ~~~~~~~~~~~
    + CategoryInfo          : ObjectNotFound: (.\build.ps1:String) [], CommandNotFoundException
    + FullyQualifiedErrorId : CommandNotFoundException

error: Recipe `build-native` failed on line 58 with exit code 1

```

## Build Failure - 2026-08-26 15:05:06

### Smoke FAILED
Port: 11010
timeout: port 11010 never opened after 30s

## assfix 2026-09-08 — MCPB pack OK

- `make-mcpb.ps1` exit 0: `dist/grandorgue-mcp-v0.3.0.mcpb` (33 KB, 17 files),
  bundle-info verified; `mcpb/src` self-import assert passed.
- Restored `scripts/mcpb-pack.ps1` (was deleted in worktree) as a thin wrapper
  over fleet `make-mcpb.ps1`; `just mcpb` uses it. NOTE: vendored
  `just mcpb-pack` (fleet.just → `mcpb/pack.ps1`) cannot work — the pack
  script wipes + re-scaffolds `mcpb/` every run, and just forbids overriding
  the recipe locally. Flagged as fleet-template gap.
- Added canonical icon source `native/icons/icon.png` (256x256); verified it
  lands in the bundle as `mcpb/assets/icon.png`. Do NOT commit files under
  `mcpb/` by hand — they regenerate (only `mcpb/assets/prompts/*` survive).
- Prompts still runt (system 309/3000w, user 85/4000w, examples 1/100) —
  needs an LLM generation pass before the bundle is store-ready.
- Pyright baseline: 60 pre-existing errors (anyio `to_thread` stubs, mido
  optional-import unbounds); CI pyright step is advisory (`continue-on-error`)
  until that baseline is fixed. My 4 new-code errors fixed.
- Tier 2 2026-09-08: pyright 60 -> 26. Fixed all mido unbounds (Any-annotated
  optional import, `_make_message` helper, port-local capture), the shutdown
  return-type error, my stream/body errors, and the one missing import (kept
  the runtime-correct path with a targeted resolver ignore). All 26 remaining
  are `anyio 4.13 to_thread.run_sync` stub-resolution under pyright 1.1.411 —
  environmental, needs a fleet-wide anyio/pyright pairing decision.
