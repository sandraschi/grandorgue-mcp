# grandorgue-mcp stub and fake audit, 2026-11-30

Scope: 86 handlers (52 REST, 34 MCP tools). Method: AST scan, source reading of the suspicious ones, live GET probes of about 16 endpoints. Not every handler was exercised end to end. Items are marked CONFIRMED (read the code and/or saw it misbehave) or UNVERIFIED (not checked).

## A. Fake success (returns OK, does nothing real) - CONFIRMED, 4
1. organ_manager.load_organ: only sets loaded=True in memory. GO is never told anything.
2. go_unload_organ: flips the same flag, nothing happens in GO.
3. go_marketplace_download / api download: reports success without a verified download or install.
4. auto_load.ensure_organ_loaded: drives GO through UI automation via pywinauto-mcp at 127.0.0.1:10788. Failure paths are swallowed, so the caller sees "loaded". This is why "load" does nothing visible in GO.

## B. Fabricated data - CONFIRMED, 4
5. Status "organ" field comes from last_organ.json, not from GO. It showed Burea_Funeral_Chapel while GO had the demo organ loaded, with 0 stops.
6. /api/organs "installed" list is derived partly from the same stale name. Needs re-check now that the Burea folder exists on disk.
7. /api/capabilities and /api/v1/diagnostics report 31 tools. There are 34.
8. OrganConsole.tsx uses a hardcoded generic stop list (CC 20+), unrelated to the real stops of the loaded organ (the demo has 47).

## C. Static data presented as live - CONFIRMED, 4
9. Organ catalog (hardcoded URLs).
10. Marketplace list (hardcoded URLs).
11. Bach catalog.
12. Skills list.

## D. Labeled mock - CONFIRMED, 1
13. Dashboard MOCK KPI block (it says MOCK, so honest, but still not data).

## E. Misleading status - CONFIRMED, 2 (1 fixed)
14. MidiBridge.connect() reported connected based only on the output port. Fixed in 00ed1f1 (midi_input_connected, go_midi_input_configured, dashboard warning).
15. "GrandOrgue MCP Out" loopMIDI port does not exist, so GO to webapp feedback (key and stop state) is dead. Not fixed.

## F. Junk - CONFIRMED, 1
16. Depot contains ._fugue3.mid (macOS resource fork); playback logs errors.

## G. Not checked - UNVERIFIED, about 6
- registrations CRUD (list is empty, persistence untested)
- go_combination, go_enclosure, go_crescendo, drawstop CC semantics (the demo organ mapping I wrote used CC 20+N; GO value semantics not confirmed)
- status_card
- OrganVisualizer data source
- api_llm_install
- the pywinauto-mcp dependency being up at all

## Real (checked)
LLM discovery, log buffer, settings, MIDI port listing, MIDI file depot listing, MIDI Player file loading (after fix), config injection of the MCP In port into GO.

## Count
16 confirmed problems (4 fake-success, 4 fabricated, 4 static-as-live, 1 mock, 2 misleading status, 1 junk; 1 of these fixed), about 6 unverified. Of 86 handlers, the organ lifecycle cluster (load, unload, download, list, status) is where the lying is concentrated.

## Status after remediation (same day)

Fixed and verified live against GrandOrgue 3.17.3 with the Burea Gravkapell sample set:
- Organ load is real: the bridge restarts GO with the organ path and confirms via the GO window title (5.6 to 7.9 s). Unload and download report only what actually happened.
- Organ status comes from GO's window title, never from last_organ.json.
- The stop list is parsed from the organ definition (ODF). The console renders it from /api/organ; the hardcoded list is gone.
- The MIDI map (notes, stop CCs, enclosure) is derived per organ and written to GO's per-organ .cmb (hash and cp1252 encoding verified; GO accepts it without warnings).
- Dashboard MOCK KPIs removed, Marketplace stop and manual counts for unverified catalog entries removed, the dead Load button now loads, AppleDouble depot files hidden, keystroke injection (win32midi) deleted.

Not proven: that GO produces sound from MIDI sent by the bridge or the GX61. Screenshot diffs, the Windows per-process audio meter and GO's own level meter all read zero, but none of them passed a positive control, so this is neither confirmed nor ruled out.

## Update 2026-12-02: MIDI silence root cause found and fixed

GO ignores MIDI ports whose name contains "GrandOrgue" and the bridge port was named "GrandOrgue MCP In". Second cause: the bridge never opened its port unless Connect was clicked, and the web keyboard swallowed the resulting HTTP 400. Both fixed in 0.4.1 (ports renamed to Organ Bridge In/Out, auto-connect). Bridge to GO is now verified with GO's MIDI event log, the panel and the audio meter. Lesson for detectors: posted mouse clicks must go to the inner panel child window, and GO's MIDI event log is the ground truth for reception.
