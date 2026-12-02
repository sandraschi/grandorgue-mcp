"""MIDI bridge to GrandOrgue via mido + python-rtmidi."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

try:
    import mido
    from mido import Message, MidiFile

    _MIDO_OK = True
except ImportError:
    # mido ships no type stubs: bind names as Any so the optional-dependency
    # pattern type-checks. All uses are guarded by _MIDO_OK / asserts.
    _MIDO_OK = False
    mido: Any = None
    Message: Any = None
    MidiFile: Any = None


def _make_message(*args: Any, **kwargs: Any) -> Any:
    """Build a mido Message; single place asserting mido is present."""
    assert Message is not None, "mido not available"
    return Message(*args, **kwargs)


from grandorgue_mcp.models import MidiDeviceStatus, MidiPortInfo

logger = logging.getLogger(__name__)

# Incoming CC classification. GrandOrgue's mapping is per-organ; these are the
# defaults this bridge sends (set_crescendo uses CRESCENDO_CC) and therefore
# the ones we recognize coming back. Ranges are disjoint by construction.
CRESCENDO_CC = 8
ENCLOSURE_CCS = (1, 7, 11)


class MidiBridge:
    def __init__(self, go_output_name: str = "Organ Bridge In", go_input_name: str = "Organ Bridge Out"):
        self._go_output_name = go_output_name
        self._go_input_name = go_input_name
        self._out_port: Any | None = None
        self._in_port: Any | None = None
        self._connected = False
        self._stop_state: dict[str, bool] = {}
        self._active_notes: dict[int, bool] = {}
        self._crescendo = 0
        self._enclosures: dict[str, int] = {}
        self._callbacks: dict[str, list[Callable]] = {
            "stop_change": [],
            "note_on": [],
            "note_off": [],
            "crescendo": [],
            "enclosure": [],
        }
        self._lock = threading.Lock()
        self._listen_thread: threading.Thread | None = None
        self._playback_thread: threading.Thread | None = None
        self._stop_playback_flag = False
        # The bridge opens its port by itself whenever it is needed; only an
        # explicit disconnect() switches that off (until the next connect()).
        self._auto_connect = True
        self._last_attempt = 0.0
        self._connect_lock = threading.Lock()

    @property
    def connected(self) -> bool:
        if not self._connected and self._auto_connect:
            self._try_auto_connect()
        return self._connected

    def _try_auto_connect(self) -> None:
        now = time.monotonic()
        if now - self._last_attempt < 3.0 or not self._connect_lock.acquire(blocking=False):
            return
        try:
            self._last_attempt = now
            self.connect()
        except Exception:
            self._connected = False
        finally:
            self._connect_lock.release()

    @property
    def input_connected(self) -> bool:
        """True when the GrandOrgue -> bridge direction (feedback) is open."""
        return self._in_port is not None

    @property
    def go_input_name(self) -> str:
        return self._go_input_name

    @property
    def go_output_name(self) -> str:
        return self._go_output_name

    def configure(self, go_input_name: str, go_output_name: str) -> None:
        if self._connected:
            raise RuntimeError("Disconnect MIDI before changing port names")
        self._go_input_name = go_input_name
        self._go_output_name = go_output_name

    def list_ports(self) -> MidiDeviceStatus:
        if not _MIDO_OK:
            return MidiDeviceStatus()
        assert mido is not None, "mido not available"
        inputs = []
        outputs = []
        for name in mido.get_input_names():
            inputs.append(MidiPortInfo(name=name, port_type="input", connected=name == self._go_input_name))
        for name in mido.get_output_names():
            outputs.append(MidiPortInfo(name=name, port_type="output", connected=name == self._go_output_name))
        return MidiDeviceStatus(
            inputs=inputs,
            outputs=outputs,
            go_input_port=self._go_input_name,
            go_output_port=self._go_output_name,
        )

    def connect(self) -> bool:
        """Open the configured MIDI ports. Blocking - run in a worker thread."""
        if not _MIDO_OK:
            return False
        assert mido is not None, "mido not available"
        mido.set_backend("mido.backends.rtmidi")

        def _resolve_port(name: str, kind: str) -> str | None:
            names = mido.get_input_names() if kind == "input" else mido.get_output_names()
            if name in names:
                return name
            matches = [n for n in names if n.startswith(name)]
            return matches[0] if matches else None

        # Connect output (sending MIDI to GrandOrgue) - required
        out_name = _resolve_port(self._go_output_name, "output")
        if out_name:
            try:
                self._out_port = mido.open_output(out_name)
            except Exception:
                self._out_port = None

        # Connect input (receiving MIDI from GrandOrgue) - optional
        in_name = _resolve_port(self._go_input_name, "input")
        if in_name:
            try:
                self._in_port = mido.open_input(in_name)
            except Exception:
                self._in_port = None

        self._connected = self._out_port is not None
        self._auto_connect = True
        if self._connected and self._in_port:
            self._start_listener()
        return self._connected

    def disconnect(self) -> None:
        self.stop_playback()
        self._auto_connect = False
        self._connected = False
        if self._listen_thread:
            self._listen_thread.join(timeout=2)
            self._listen_thread = None
        if self._in_port:
            self._in_port.close()
            self._in_port = None
        if self._out_port:
            self._out_port.close()
            self._out_port = None

    def _start_listener(self) -> None:
        def _listen():
            while self._connected and self._in_port:
                try:
                    msg = self._in_port.receive(block=False)
                    if msg is not None:
                        self._handle_incoming(msg)
                    else:
                        time.sleep(0.001)
                except Exception:
                    time.sleep(0.001)

        self._listen_thread = threading.Thread(target=_listen, daemon=True, name="midi-listener")
        self._listen_thread.start()

    def _handle_incoming(self, msg: Any) -> None:
        with self._lock:
            msg_type = msg.type
            if msg_type == "control_change":
                ctrl = msg.control
                val = msg.value
                if ctrl == CRESCENDO_CC:
                    self._crescendo = val
                    for cb in self._callbacks["crescendo"]:
                        cb(val)
                elif ctrl in ENCLOSURE_CCS:
                    self._enclosures[str(ctrl)] = val
                    for cb in self._callbacks["enclosure"]:
                        cb(ctrl, val)
                else:
                    self._stop_state[str(ctrl)] = val >= 64
                    for cb in self._callbacks["stop_change"]:
                        cb(ctrl, val >= 64)
            elif msg_type == "note_on" and msg.velocity > 0:
                self._active_notes[msg.note] = True
                for cb in self._callbacks["note_on"]:
                    cb(msg.channel, msg.note, msg.velocity)
            elif msg_type == "note_off" or (msg_type == "note_on" and msg.velocity == 0):
                self._active_notes.pop(msg.note, None)
                for cb in self._callbacks["note_off"]:
                    cb(msg.channel, msg.note)

    def on(self, event: str, callback: Callable) -> None:
        if event in self._callbacks:
            self._callbacks[event].append(callback)

    def play_note(self, channel: int, note: int, velocity: int = 64) -> None:
        if self._out_port and self._connected:
            self._out_port.send(_make_message("note_on", channel=channel, note=note, velocity=velocity))

    def release_note(self, channel: int, note: int) -> None:
        if self._out_port and self._connected:
            self._out_port.send(_make_message("note_off", channel=channel, note=note))

    def set_stop(self, cc: int, state: bool, channel: int = 0) -> None:
        """Send a drawstop control. channel is the 0-based mido channel."""
        if self._out_port and self._connected:
            val = 127 if state else 0
            self._out_port.send(_make_message("control_change", channel=channel, control=cc, value=val))
            self._stop_state[str(cc)] = state

    def set_crescendo(self, value: int) -> None:
        if self._out_port and self._connected:
            self._out_port.send(_make_message("control_change", control=CRESCENDO_CC, value=max(0, min(127, value))))
            self._crescendo = value

    def set_enclosure(self, cc: int, value: int, channel: int = 0) -> None:
        """Send an enclosure position (0-127). channel is the 0-based mido channel."""
        if self._out_port and self._connected:
            self._out_port.send(
                _make_message("control_change", channel=channel, control=cc, value=max(0, min(127, value)))
            )
            self._enclosures[str(cc)] = value

    def trigger_combination(self, number: int) -> None:
        if self._out_port and self._connected:
            self._out_port.send(_make_message("program_change", program=min(127, max(0, number - 1))))

    def all_notes_off(self) -> None:
        if self._out_port and self._connected:
            for ch in range(16):
                self._out_port.send(_make_message("control_change", channel=ch, control=123, value=0))

    def send_sysex(self, data: bytes) -> None:
        if self._out_port and self._connected:
            # mido expects sysex data without the F0/F7 framing bytes
            payload = bytes(data)
            if payload[:1] == b"\xf0":
                payload = payload[1:]
            if payload[-1:] == b"\xf7":
                payload = payload[:-1]
            self._out_port.send(_make_message("sysex", data=payload))

    # -- MIDI file playback ---------------------------------------------------

    def play_midi_file(self, path: str | Path) -> str:
        """Play a MIDI file through the connected GrandOrgue output port.

        Serialized: an active playback is stopped before the new one starts.
        Runs in a background daemon thread; returns immediately.
        """
        if not _MIDO_OK:
            return "mido not available"
        assert MidiFile is not None, "mido not available"
        if not self._connected or not self._out_port:
            return "MIDI bridge not connected"
        path = Path(path)
        if not path.exists():
            return f"MIDI file not found: {path}"

        # Stop any active playback before starting a new one
        if self._playback_thread and self._playback_thread.is_alive():
            self._stop_playback_flag = True
            self._playback_thread.join(timeout=2)
            self.all_notes_off()

        self._stop_playback_flag = False

        out = self._out_port
        if out is None:
            return "MIDI bridge not connected"

        def _play():
            try:
                mid = MidiFile(str(path))
                for msg in mid.play():
                    if self._stop_playback_flag or not self._connected:
                        break
                    if not msg.is_meta:
                        out.send(msg)
            except Exception:
                logger.exception("MIDI playback failed: %s", path.name)
            finally:
                self.all_notes_off()

        self._playback_thread = threading.Thread(target=_play, daemon=True, name="midi-playback")
        self._playback_thread.start()
        return f"Playing: {path.name}"

    def stop_playback(self) -> str:
        """Stop any active MIDI file playback and cut all notes."""
        self._stop_playback_flag = True
        if self._playback_thread and self._playback_thread.is_alive():
            self._playback_thread.join(timeout=2)
        self.all_notes_off()
        return "Playback stopped"

    @property
    def playback_active(self) -> bool:
        """Whether a MIDI file playback thread is currently running."""
        return bool(self._playback_thread and self._playback_thread.is_alive())


midi_bridge = MidiBridge()
