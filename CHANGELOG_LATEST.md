# grandorgue-mcp v0.4.2 - 2026-12-26

The Claude Desktop extension starts again, and there is now a Windows desktop installer.

## Download

- **Windows desktop app**: `grandorgue-mcp-0.4.2-setup.exe`. Web console and backend in one per-user install. Not code-signed: Windows SmartScreen shows a warning, choose *More info* > *Run anyway*.
- **Claude Desktop (Windows) extension**: `irm https://github.com/sandraschi/grandorgue-mcp/releases/latest/download/install.ps1 | iex`, or open `grandorgue-mcp-0.4.2.mcpb`. Restart Claude Desktop from the tray afterwards.

Both need [GrandOrgue](https://github.com/GrandOrgue/grandorgue/releases) and, on Windows, two loopMIDI ports. See [MIDI_SETUP.md](https://github.com/sandraschi/grandorgue-mcp/blob/main/docs/MIDI_SETUP.md).

## Fixed

- The 0.4.1 extension did not start in Claude Desktop. Install this one over it.
- The desktop app no longer stops other programs that use its port, and no longer asks for administrator rights to do so.
- Upgrading an old desktop install could leave the app without a backend.

## Changed

- The desktop app's backend uses port 11298 (was 11244).

## Verification

The installer in this release was installed over 0.3.0, clicked through on all 21 pages and uninstalled again (12 of 12 checks). The extension was started from a clean unpack without the developer environment. This release changes startup and packaging only; no organ was played for this test. Checksums are in `SHA256SUMS.txt`.
