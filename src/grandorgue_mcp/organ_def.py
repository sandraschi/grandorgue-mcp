"""Read GrandOrgue organ definitions (ODF) and derive a per-organ MIDI map.

Everything here is derived from the organ files and GrandOrgue's own rules:
the stop list comes from the ODF, and the MIDI map is written into the
organ's saved-settings file (.cmb) so GrandOrgue really listens to it.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import os
import re
import shutil
import time
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

# MIDI convention used by this bridge (channels are 1-based here).
CONTROL_CHANNEL = 16  # drawstops and tremulants: ControlChange on this channel
ENCLOSURE_CHANNEL = 15  # enclosures: ControlChange on this channel
STOP_CC_BASE = 20  # first stop CC; 108 controls fit (CC 20..127)
ENCLOSURE_CC_BASE = 11  # enclosure i uses CC 10 + i
PEDAL_CHANNEL = 4

_RECV_KEY_RE = re.compile(
    r"^(NumberOfMIDIEvents|MIDI(Device|EventType|Channel|LowerKey|UpperKey|KeyShift|Key|"
    r"LowerLimit|UpperLimit|LowerVelocity|UpperVelocity|Debounce)\d{3})$"
)


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def parse_ini(text: str) -> dict[str, dict[str, str]]:
    """Parse INI text into {section: {key: value}}. Section lookup keeps case as written."""
    sections: dict[str, dict[str, str]] = {}
    cur: dict[str, str] | None = None
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith((";", "#")):
            continue
        if s.startswith("[") and s.endswith("]"):
            cur = sections.setdefault(s[1:-1], {})
        elif cur is not None and "=" in s:
            k, _, v = s.partition("=")
            cur[k.strip()] = v.strip()
    return sections


def _get(sec: dict[str, str] | None, key: str, default: str = "") -> str:
    if not sec:
        return default
    for k, v in sec.items():
        if k.lower() == key.lower():
            return v
    return default


def _int(value: str, default: int = 0) -> int:
    m = re.match(r"\s*(-?\d+)", value or "")
    return int(m.group(1)) if m else default


@dataclass
class Control:
    kind: str  # "stop" | "tremulant"
    group: str  # ODF section name, also the .cmb section name
    name: str
    manual: str = ""
    channel: int | None = None  # 1-based MIDI channel, None if the map is full
    cc: int | None = None


@dataclass
class ManualDef:
    group: str  # "Manual000" is the pedal
    index: int
    name: str
    is_pedal: bool
    midi_input: int
    first_note: int
    keys: int
    channel: int = 1  # 1-based MIDI channel the map assigns for notes
    stops: list[Control] = field(default_factory=list)


@dataclass
class EnclosureDef:
    group: str
    name: str
    channel: int
    cc: int


@dataclass
class OrganDef:
    church_name: str
    builder: str
    odf_path: str
    archive_path: str | None
    manuals: list[ManualDef]
    tremulants: list[Control]
    enclosures: list[EnclosureDef]
    coupler_count: int = 0

    @property
    def stop_count(self) -> int:
        return sum(len(m.stops) for m in self.manuals) + len(self.tremulants)

    def controls(self) -> list[Control]:
        out: list[Control] = []
        for m in self.manuals:
            out.extend(m.stops)
        out.extend(self.tremulants)
        return out

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["stop_count"] = self.stop_count
        return d


def _section(sections: dict[str, dict[str, str]], name: str) -> dict[str, str] | None:
    for k, v in sections.items():
        if k.lower() == name.lower():
            return v
    return None


def parse_odf_text(text: str, odf_path: str, archive_path: str | None = None) -> OrganDef:
    sec = parse_ini(text)
    organ = _section(sec, "Organ") or {}
    n_manuals = _int(_get(organ, "NumberOfManuals"))
    has_pedals = _get(organ, "HasPedals").upper().startswith("Y")
    manuals: list[ManualDef] = []
    order = ([0] if has_pedals else []) + list(range(1, n_manuals + 1))
    for idx in order:
        group = f"Manual{idx:03d}"
        ms = _section(sec, group)
        if ms is None:
            continue
        stops: list[Control] = []
        for i in range(1, _int(_get(ms, "NumberOfStops")) + 1):
            ref = _int(_get(ms, f"Stop{i:03d}"))
            sgroup = f"Stop{ref:03d}"
            ss = _section(sec, sgroup) or {}
            stops.append(Control("stop", sgroup, _get(ss, "Name", sgroup), _get(ms, "Name", group)))
        manuals.append(
            ManualDef(
                group=group,
                index=idx,
                name=_get(ms, "Name", group),
                is_pedal=idx == 0,
                midi_input=_int(_get(ms, "MIDIInputNumber")),
                first_note=_int(_get(ms, "FirstAccessibleKeyMIDINoteNumber"), 36),
                keys=_int(_get(ms, "NumberOfAccessibleKeys")),
                stops=stops,
            )
        )
    tremulants = []
    for i in range(1, _int(_get(organ, "NumberOfTremulants")) + 1):
        group = f"Tremulant{i:03d}"
        ts = _section(sec, group) or {}
        tremulants.append(Control("tremulant", group, _get(ts, "Name", group), "Tremulant"))
    enclosures = []
    for i in range(1, _int(_get(organ, "NumberOfEnclosures")) + 1):
        group = f"Enclosure{i:03d}"
        es = _section(sec, group) or {}
        enclosures.append(EnclosureDef(group, _get(es, "Name", group), 0, 0))
    org = OrganDef(
        church_name=_get(organ, "ChurchName"),
        builder=_get(organ, "OrganBuilder"),
        odf_path=odf_path,
        archive_path=archive_path,
        manuals=manuals,
        tremulants=tremulants,
        enclosures=enclosures,
        coupler_count=_int(_get(organ, "NumberOfDivisionalCouplers")),
    )
    assign_midi(org)
    return org


def assign_midi(org: OrganDef) -> None:
    """Assign MIDI channels and CCs. Deterministic, derived only from the organ layout."""
    keyboards = [m for m in org.manuals if not m.is_pedal]
    for n, m in enumerate(keyboards, start=1):
        m.channel = min(n, 14)
    for m in org.manuals:
        if m.is_pedal:
            m.channel = PEDAL_CHANNEL if len(keyboards) < PEDAL_CHANNEL else min(len(keyboards) + 1, 14)
    ordinal = 0
    for c in org.controls():
        cc = STOP_CC_BASE + ordinal
        if cc <= 127:
            c.channel, c.cc = CONTROL_CHANNEL, cc
        ordinal += 1
    for i, e in enumerate(org.enclosures, start=1):
        e.channel, e.cc = ENCLOSURE_CHANNEL, 10 + i


def parse_odf(path: str | Path, archive_path: str | Path | None = None) -> OrganDef:
    """Parse an ODF on disk, or an ODF member of a .orgue archive when archive_path is given."""
    if archive_path:
        with zipfile.ZipFile(archive_path) as z:
            raw = z.read(str(path).replace("\\", "/"))
        return parse_odf_text(_decode(raw), str(path), str(archive_path))
    p = Path(path)
    return parse_odf_text(_decode(p.read_bytes()), str(p))


def peek_church_name(path: Path) -> str:
    """Read only the [Organ] header cheaply (large ODFs are not fully parsed)."""
    try:
        with path.open("rb") as fh:
            head = _decode(fh.read(8192))
    except OSError:
        return ""
    return _get(_section(parse_ini(head), "Organ"), "ChurchName")


# -- GrandOrgue settings file (.cmb) -------------------------------------------


def _wide(s: str) -> bytes:
    return s.encode("utf-16-le") + b"\x00\x00"


def organ_hash(odf_path: str, archive_id: str | None = None) -> str:
    """Reproduce GOOrgan::GetOrganHash (verified against the shipped demo organ)."""
    h = hashlib.sha1()
    if archive_id:
        h.update(_wide(archive_id))
        h.update(_wide(odf_path))
    else:
        h.update(_wide(os.path.normcase(os.path.abspath(odf_path))))
    return h.hexdigest().upper()


def cmb_text(org: OrganDef) -> dict[str, dict[str, str]]:
    """The MIDI receiver sections this bridge wants in the organ's settings file."""
    out: dict[str, dict[str, str]] = {}

    def recv(kind: str, channel: int, key: int | None, shift: bool = False) -> dict[str, str]:
        d = {"NumberOfMIDIEvents": "1", "MIDIDevice001": "", "MIDIEventType001": kind, "MIDIChannel001": str(channel)}
        if shift:
            d.update({"MIDILowerKey001": "0", "MIDIUpperKey001": "127", "MIDIKeyShift001": "0"})
        elif key is not None:
            d["MIDIKey001"] = str(key)
        return d

    for m in org.manuals:
        out[m.group] = recv("Note", m.channel, None, shift=True)
    for c in org.controls():
        if c.cc is not None and c.channel is not None:
            out[c.group] = recv("ControlChange", c.channel, c.cc)
    for e in org.enclosures:
        out[e.group] = recv("ControlChange", e.channel, e.cc)
    return out


def merge_cmb(existing: str, org: OrganDef) -> str:
    """Merge our receiver sections into existing settings text, keeping everything else."""
    want = cmb_text(org)
    lines = existing.splitlines()
    out: list[str] = []
    cur: str | None = None
    seen: set[str] = set()
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            cur = s[1:-1]
            seen.add(cur)
            out.append(line)
            if cur in want:
                out.extend(f"{k}={v}" for k, v in want[cur].items())
            continue
        if cur in want and "=" in s and _RECV_KEY_RE.match(s.split("=", 1)[0]):
            continue  # replaced by our entries
        out.append(line)
    if "Organ" not in seen:
        out = ["[Organ]", f"ChurchName={org.church_name}", "", *out]
    for sec, kv in want.items():
        if sec not in seen:
            out.append("")
            out.append(f"[{sec}]")
            out.extend(f"{k}={v}" for k, v in kv.items())
    return "\n".join(out).rstrip("\n") + "\n"


def write_midi_map(org: OrganDef, setting_dir: Path, archive_id: str | None = None) -> Path:
    """Write/merge the MIDI map into the organ's .cmb. GrandOrgue must not be running."""
    setting_dir.mkdir(parents=True, exist_ok=True)
    path = setting_dir / f"{organ_hash(org.odf_path, archive_id)}-0.cmb"
    existing = ""
    if path.exists():
        raw = path.read_bytes()
        try:
            existing = _decode(gzip.decompress(raw))
        except OSError:
            existing = _decode(raw)
        backup = path.with_suffix(f".cmb.bak-{time.strftime('%Y%m%d')}")
        if not backup.exists():
            shutil.copy2(path, backup)
    new = merge_cmb(existing, org)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as fh:
        fh.write(new.encode("cp1252", errors="replace"))  # GrandOrgue reads/writes settings as cp1252
    path.write_bytes(buf.getvalue())
    return path
