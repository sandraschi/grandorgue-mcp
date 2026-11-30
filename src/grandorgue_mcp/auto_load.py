"""Remember the last organ that was really loaded (written only after a verified load)."""

from __future__ import annotations

import json
import os
from pathlib import Path

STATE_FILE = (
    Path(os.getenv("GO_CONFIG_DIR", str(Path.home() / "AppData" / "Roaming" / "GrandOrgue-mcp"))) / "last_organ.json"
)


def save_last_organ(name: str, path: str) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({"name": name, "path": path, "version": 1}))


def load_last_organ() -> dict | None:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            return None
    return None


def clear_last_organ() -> None:
    STATE_FILE.unlink(missing_ok=True)
