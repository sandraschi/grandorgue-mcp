# grandorgue-mcp v0.4.1 - 2026-12-02

MIDI actually reaches GrandOrgue now.

- Root cause of the silent console: GrandOrgue never opens a MIDI port whose name contains "GrandOrgue". The bridge port was "GrandOrgue MCP In". Ports are now Organ Bridge In and Organ Bridge Out (create both in loopMIDI); old saved settings are migrated.
- The bridge connects by itself at startup and on demand; previously every note returned HTTP 400 until Connect was clicked.
- Verified end to end against GO 3.17.3: GO's MIDI event log, moving stops and keys on the panel, audio meter.
- Hardware keyboards are opened by GO directly and are not part of this fix.
