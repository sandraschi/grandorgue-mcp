"""GrandOrgue process lifecycle management."""

from __future__ import annotations

import csv
import gzip
import io
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from grandorgue_mcp.models import GrandOrgueProcessInfo
from grandorgue_mcp.organ_def import OrganDef, write_midi_map
from grandorgue_mcp.settings_store import grandorgue_config_path, load_settings, resolve_go_exe


def _creationflags() -> int:
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW
    return 0


def _powershell_exe() -> str:
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    return str(os.path.join(system_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"))


def _tasklist_exe() -> str:
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    return str(os.path.join(system_root, "System32", "tasklist.exe"))


MCP_MIDI_PORT = "GrandOrgue MCP In"
_TITLE_RE = re.compile(r"^GrandOrgue v[\w.\-]+ - (?P<organ>.+)$")
_WM_CLOSE = 0x0010


def go_windows(pids: list[int]) -> list[tuple[int, int, str]]:
    """Visible top-level windows of the given processes: (hwnd, pid, title). Windows only."""
    if sys.platform != "win32" or not pids:
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    found: list[tuple[int, int, str]] = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd: Any, _lparam: Any) -> bool:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value:
                found.append((int(hwnd), pid.value, buf.value))
        return True

    user32.EnumWindows(enum_proc(_cb), 0)
    return found


def _read_config_text() -> str | None:
    path = Path(grandorgue_config_path())
    if not path.exists():
        return None
    try:
        return gzip.decompress(path.read_bytes()).decode("utf-8", errors="replace")
    except Exception:
        return None


def go_config_value(key: str) -> str | None:
    """First value of a top-level key in GrandOrgue's own config (for example SettingPath)."""
    text = _read_config_text()
    if text is None:
        return None
    for line in text.splitlines():
        k, _, v = line.partition("=")
        if k == key and v:
            return v
    return None


def go_setting_dir() -> Path:
    """Directory where GrandOrgue keeps per-organ saved settings (.cmb)."""
    value = go_config_value("SettingPath")
    if value:
        return Path(value)
    return Path.home() / "Documents" / "GrandOrgue" / "Data"


def add_midi_input_device(text: str, port_name: str = MCP_MIDI_PORT) -> tuple[str, bool]:
    """Ensure a GrandOrgue config text has an enabled winmm input device for ``port_name``.

    Handles any existing ``Count`` and the GO 3.x ``Device001=`` key layout.
    Returns ``(new_text, changed)``; line endings are preserved.
    """
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(eol)
    start = next((i for i, ln in enumerate(lines) if ln.strip() == "[MIDIIn]"), None)
    if start is None:
        return text, False
    end = start + 1
    while end < len(lines) and not lines[end].startswith("["):
        end += 1
    section = lines[start + 1 : end]
    while section and not section[-1].strip():
        section.pop()
    trailing = lines[start + 1 + len(section) : end]

    count = 0
    count_idx = None
    for i, ln in enumerate(section):
        if ln.startswith("Count="):
            count_idx = i
            try:
                count = int(ln.split("=", 1)[1])
            except ValueError:
                count = 0

    for ln in section:
        key, _, val = ln.partition("=")
        if key.startswith("Device") and key[6:].isdigit() and port_name in val:
            enabled = f"{key}Enabled"
            for j, other in enumerate(section):
                if other.startswith(enabled + "="):
                    if other == f"{enabled}=Y":
                        return text, False
                    section[j] = f"{enabled}=Y"
                    break
            else:
                section.append(f"{enabled}=Y")
            return eol.join(lines[: start + 1] + section + trailing + lines[end:]), True

    n = count + 1
    name = f"winmm: {port_name}"
    section += [
        f"Device{n:03d}={name}",
        f"Device{n:03d}ApiName=winmm",
        f"Device{n:03d}Enabled=Y",
        f"Device{n:03d}PortName=Rt",
        f"Device{n:03d}RegEx={name}",
        f"Device{n:03d}Shift=0",
    ]
    if count_idx is not None:
        section[count_idx] = f"Count={n}"
    else:
        section.insert(0, f"Count={n}")
    return eol.join(lines[: start + 1] + section + trailing + lines[end:]), True


class GoProcessManager:
    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._exe_path: str | None = None
        self._last_error: str | None = None
        self._spawned = False
        self._version_cache: tuple[str, float, str | None] | None = None
        self.refresh_exe_path()

    def refresh_exe_path(self) -> str | None:
        self._exe_path = resolve_go_exe()
        return self._exe_path

    def set_exe_path(self, path: str | None) -> None:
        self._exe_path = path

    def _find_running_pids(self) -> list[int]:
        if sys.platform == "win32":
            try:
                result = subprocess.run(
                    [_tasklist_exe(), "/FI", "IMAGENAME eq GrandOrgue.exe", "/FO", "CSV", "/NH"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                pids: list[int] = []
                for row in csv.reader(io.StringIO(result.stdout)):
                    if len(row) >= 2 and row[0] == "GrandOrgue.exe" and row[1].isdigit():
                        pids.append(int(row[1]))
                return pids
            except Exception:
                return []
        pgrep = shutil.which("pgrep") or "/usr/bin/pgrep"
        try:
            result = subprocess.run(
                [pgrep, "-x", "GrandOrgue"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return [int(pid) for pid in result.stdout.split() if pid.isdigit()]
        except Exception:
            return []

    def _resolve_running_pid(self) -> int | None:
        if self._process and self._process.poll() is None:
            return self._process.pid
        pids = self._find_running_pids()
        return pids[0] if pids else None

    def discover(self) -> GrandOrgueProcessInfo:
        pid = self._resolve_running_pid()
        info = GrandOrgueProcessInfo(
            running=pid is not None,
            error=self._last_error,
            pid=pid,
        )
        exe = self.refresh_exe_path()
        if exe:
            info.exe_path = exe
            info.config_path = str(grandorgue_config_path())
        info.version = self._detect_version()
        return info

    def _detect_version(self) -> str | None:
        """Read version from the executable metadata - GO has no --version flag.

        Result is cached per (exe path, mtime): the frontend polls /api/status
        every few seconds and spawning PowerShell on every poll stalls the
        event loop and burns CPU for a value that never changes at runtime.
        """
        exe = self.refresh_exe_path()
        if not exe:
            return None
        try:
            mtime = os.path.getmtime(exe)
        except OSError:
            mtime = 0.0
        if self._version_cache and self._version_cache[0] == exe and self._version_cache[1] == mtime:
            return self._version_cache[2]
        version_str: str | None = None
        if sys.platform == "win32":
            try:
                result = subprocess.run(
                    [
                        _powershell_exe(),
                        "-NoProfile",
                        "-Command",
                        f"(Get-Item -LiteralPath '{exe}').VersionInfo.ProductVersion",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                version = result.stdout.strip()
                if version:
                    version_str = f"GrandOrgue {version}"
            except Exception:
                pass
        self._version_cache = (exe, mtime, version_str)
        return version_str

    def window_titles(self) -> list[str]:
        return [title for _h, _p, title in go_windows(self._find_running_pids())]

    def loaded_organ_name(self) -> str | None:
        """Organ name shown in GrandOrgue's main window title, None if none is loaded."""
        for title in self.window_titles():
            m = _TITLE_RE.match(title)
            if m:
                return m.group("organ")
        return None

    def is_loading(self) -> bool:
        return any(t.startswith("Loading sample set") for t in self.window_titles())

    def close_all(self, grace: float = 8.0) -> bool:
        """Ask every GrandOrgue instance to close, then kill what remains. True if none is left."""
        pids = self._find_running_pids()
        if not pids:
            return True
        if sys.platform == "win32":
            import ctypes

            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            for hwnd, _pid, _title in go_windows(pids):
                user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0)
        deadline = time.time() + grace
        while time.time() < deadline and self._find_running_pids():
            time.sleep(0.5)
        for pid in self._find_running_pids():
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/F", "/PID", str(pid)],
                    capture_output=True,
                    timeout=10,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
        time.sleep(1.0)
        self._process = None
        return not self._find_running_pids()

    def load_organ(self, org: OrganDef, timeout: float = 300.0) -> dict[str, Any]:
        """Really load an organ: restart GrandOrgue with the ODF and wait for it to say so.

        GrandOrgue has no live "load" command, so the process is restarted with the
        ODF path as argument. The per-organ MIDI map is written while it is stopped.
        Success is reported only when the main window title shows the organ.
        """
        exe = self.refresh_exe_path()
        if not exe:
            raise FileNotFoundError("GrandOrgue executable not found. Set it in Settings.")
        if org.archive_path:
            raise NotImplementedError("Loading organs from packages is not supported yet")
        if not Path(org.odf_path).exists():
            raise FileNotFoundError(f"Organ definition not found: {org.odf_path}")
        started = time.time()
        if not self.close_all():
            raise RuntimeError("Could not stop the running GrandOrgue process")
        cmb = write_midi_map(org, go_setting_dir())
        self._ensure_midi_config()
        self._last_error = None
        self._spawned = True
        self._process = self._launch(exe, org.odf_path)
        want = org.church_name.strip()
        while time.time() - started < timeout:
            if self._process.poll() is not None:
                self._spawned = False
                err = ""
                if self._process.stderr:
                    err = self._process.stderr.read().decode("utf-8", errors="replace").strip()
                self._process = None
                raise RuntimeError(err or "GrandOrgue exited while loading the organ")
            name = self.loaded_organ_name()
            if name and (name == want or name.startswith(want) or want.startswith(name)):
                return {
                    "church_name": name,
                    "seconds": round(time.time() - started, 1),
                    "settings_file": str(cmb),
                    "pid": self._process.pid,
                }
            time.sleep(1.0)
        raise TimeoutError(f"GrandOrgue did not report '{want}' loaded within {int(timeout)} s")

    def _launch(self, exe: str, organ_path: str | None = None) -> subprocess.Popen:
        cmd = [exe]
        if organ_path:
            cmd.append(organ_path)
        return subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=_creationflags(),
        )

    def _ensure_midi_config(self) -> bool:
        """Make sure GrandOrgue has an enabled MIDI input for the MCP loopMIDI port.

        Only safe while GrandOrgue is NOT running (it rewrites its config on exit).
        Returns True when the config file was changed.
        """
        config_path = Path(grandorgue_config_path())
        if not config_path.exists():
            return False
        try:
            data = gzip.decompress(config_path.read_bytes()).decode("utf-8")
            new_data, changed = add_midi_input_device(data)
            if changed:
                buf = io.BytesIO()
                with gzip.GzipFile(fileobj=buf, mode="wb") as fh:
                    fh.write(new_data.encode("utf-8"))
                config_path.write_bytes(buf.getvalue())
            return changed
        except Exception:
            return False  # non-fatal - GO will still launch, just without MIDI input

    def midi_input_configured(self) -> bool | None:
        """True if GO's config has an enabled input for the MCP port, None if unknown."""
        config_path = Path(grandorgue_config_path())
        if not config_path.exists():
            return None
        try:
            data = gzip.decompress(config_path.read_bytes()).decode("utf-8")
        except Exception:
            return None
        return not add_midi_input_device(data)[1]

    def start(self, organ_path: str | None = None) -> GrandOrgueProcessInfo:
        existing_pid = self._resolve_running_pid()
        if existing_pid is not None:
            self._last_error = None
            return self.discover()

        exe = self.refresh_exe_path()
        if not exe:
            settings = load_settings()
            raise FileNotFoundError(
                f"GrandOrgue executable not found at '{settings.go_exe_path}'. Open Settings and set the correct path."
            )

        self._last_error = None
        self._spawned = True
        self._ensure_midi_config()
        self._process = self._launch(exe, organ_path)
        time.sleep(2)

        if self._process.poll() is not None:
            stderr = ""
            if self._process.stderr:
                stderr = self._process.stderr.read().decode("utf-8", errors="replace").strip()
            self._process = None
            self._spawned = False
            self._last_error = stderr or "GrandOrgue exited immediately after launch"
            raise RuntimeError(self._last_error)

        return self.discover()

    def stop(self) -> bool:
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
            self._process = None
            self._spawned = False
            return True

        if self._find_running_pids():
            self._last_error = "GrandOrgue is running outside MCP control. Close it manually."
            return False
        return False

    def is_running(self) -> bool:
        return self._resolve_running_pid() is not None


go_process = GoProcessManager()
