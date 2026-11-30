# grandorgue-mcp v0.4.0 - 2026-11-30

Stubs and fakes replaced with real behaviour (see docs/STUB_AUDIT_2026-11-30.md).

- Real organ load, status, unload and download; status comes from GO's window title.
- Stop list and MIDI map parsed from the organ definition; written to GO's per-organ .cmb; new tool go_organ_stops and GET /api/organ.
- Console renders the loaded organ's real stops and says so when none is loaded.
- Removed: mock KPIs, unverified catalog counts, keystroke injection. Marketplace Load now works.
- Known gap: GO's reception of MIDI is not verified by an automated test.
