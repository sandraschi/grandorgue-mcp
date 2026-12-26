"""PyInstaller entry point: HTTP sidecar for the Tauri shell, stdio for AI clients.

GRANDORGUE_TAURI=1 (set by the shell) or MCP_TRANSPORT=http -> HTTP on PORT;
otherwise stdio. See grandorgue_mcp.server.main.
"""

import os
import sys

if not getattr(sys, "frozen", False):
    # Dev run from the repo root; the frozen build already has the package.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

# Eager imports for the frozen build (TAURI_PRODUCTION_PITFALLS.md section E).
import _datetime  # noqa: F401
import _strptime  # noqa: F401

import mcp.types  # noqa: F401

from grandorgue_mcp.server import main

main()
