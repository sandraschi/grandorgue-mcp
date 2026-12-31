"""Turn a MIDI file into alphaTex, the text notation the Player page draws.

alphaTab has no MIDI importer, so the score is made here. It is a reading aid: rhythm is rounded to
32nds or 16th triplets, every MIDI track (or channel) gets one staff, and held notes become ties.
"""

from __future__ import annotations

import io
from bisect import bisect_right
from collections import defaultdict
from statistics import median
from typing import Any

import mido

QUARTER = 24  # grid units per quarter: 3 = one 32nd, 4 = one 16th triplet

_LONG = [(96, "1"), (72, "2{d}"), (48, "2"), (36, "4{d}"), (24, "4")]
_SHORT = [(18, "8{d}"), (12, "8"), (9, "16{d}"), (6, "16"), (3, "32")]
_TRIPLET = [(16, "4{tu 3}"), (8, "8{tu 3}"), (4, "16{tu 3}")]
_SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
_FLAT_KEYS = {"F", "Bb", "Eb", "Ab", "Db", "Gb", "Cb", "Dm", "Gm", "Cm", "Fm", "Bbm", "Ebm", "Abm"}

Note = tuple[float, float, int]  # start, end, pitch


def _read(data: bytes) -> tuple[dict[tuple[int, int], list[Note]], dict[str, list[tuple[float, Any]]]]:
    """Notes per (track, channel) and the metre/key/tempo changes, all in grid units."""
    try:
        midi = mido.MidiFile(file=io.BytesIO(data), clip=True)
    except Exception as exc:  # mido raises many types for damaged files
        raise ValueError(f"not a readable MIDI file: {exc}") from exc
    scale = QUARTER / midi.ticks_per_beat
    voices: dict[tuple[int, int], list[Note]] = defaultdict(list)
    meta: dict[str, list[tuple[float, Any]]] = {"ts": [(0, (4, 4))], "ks": [(0, "C")], "tempo": [(0, 120)]}
    for index, track in enumerate(midi.tracks):
        now, sounding = 0, {}
        for msg in track:
            now += msg.time
            pos = now * scale
            if msg.type == "time_signature" and msg.denominator <= 32:
                meta["ts"].append((pos, (msg.numerator, msg.denominator)))
            elif msg.type == "key_signature":
                meta["ks"].append((pos, msg.key))
            elif msg.type == "set_tempo":
                meta["tempo"].append((pos, round(mido.tempo2bpm(msg.tempo))))
            elif msg.type in ("note_on", "note_off") and msg.channel != 9:  # 9 = drums
                key = (msg.channel, msg.note)
                if key in sounding:
                    voices[index, msg.channel].append((sounding.pop(key), pos, msg.note))
                if msg.type == "note_on" and msg.velocity:
                    sounding[key] = pos
    for changes in meta.values():
        changes.sort(key=lambda c: c[0])
    return {k: v for k, v in sorted(voices.items()) if v}, meta


def _bars(end: float, changes: list[tuple[float, Any]]) -> list[tuple[int, int]]:
    """(start, length) of every bar up to `end`."""
    bars, pos = [], 0
    while pos < end or not bars:
        num, den = _at(changes, pos)
        bars.append((pos, num * 4 * QUARTER // den))
        pos += bars[-1][1]
    return bars


def _at(changes: list[tuple[float, Any]], pos: float) -> Any:
    return [value for start, value in changes if start <= pos + 1][-1]


def _quantize(notes: list[Note], bars: list[tuple[int, int]]) -> tuple[list[tuple[int, int, int]], set[int]]:
    """Snap notes to the grid. Also returns the start of every beat that is written in triplets."""
    bar_starts = [b[0] for b in bars]

    def beat(pos: float) -> int:
        bar = bar_starts[max(0, bisect_right(bar_starts, pos) - 1)]
        return bar + int(pos - bar) // QUARTER * QUARTER

    onsets: dict[int, list[float]] = defaultdict(list)
    for start, _, _ in notes:
        onsets[beat(start + 1)].append(start)
    triplets = {
        b
        for b, group in onsets.items()
        if sum(abs(p - b - 4 * round((p - b) / 4)) for p in group) + 0.5 * len(group)
        < sum(abs(p - b - 3 * round((p - b) / 3)) for p in group)
    }

    def snap(pos: float) -> int:
        b = beat(pos + 1)
        step = 4 if b in triplets else 3
        return b + step * round((pos - b) / step)

    starts = sorted({snap(n[0]) for n in notes})
    out = []
    for start, end, pitch in notes:
        s, e = snap(start), snap(end)
        i = bisect_right(starts, s)
        following = starts[i] if i < len(starts) else None
        if following and e > following >= end - 3:
            e = following  # slight overlap of legato playing
        later = starts[bisect_right(starts, max(e, s) - 1) :]
        if later and later[0] > e and later[0] - e <= min(6, end - start + 1):
            e = later[0]  # the short gap between two played notes is not a rest
        elif s < e < beat(e) + QUARTER <= e + 3:
            e = beat(e) + QUARTER  # same before a rest: fill the beat
        if e <= s:
            e = min(following or s + 6, s + 6)
        out.append((s, e, pitch))
    return out, triplets


def _pieces(pos: int, end: int, bar: int, triplets: set[int]) -> list[tuple[int, str]]:
    """Split pos..end, inside one bar, into (start, note value)."""
    out = []
    while pos < end:
        offset = (pos - bar) % QUARTER
        beat = pos - offset
        if offset == 0 and end - pos >= QUARTER:
            table, room = _LONG, end - pos
        else:
            table, room = (_TRIPLET if beat in triplets else _SHORT), min(end - pos, QUARTER - offset)
        length, value = next(((n, v) for n, v in table if n <= room), (room, ""))
        if value:
            out.append((pos, value))
        pos += length
    return out


def _staff(notes: list[Note], bars: list[tuple[int, int]], keys: list[tuple[float, Any]]) -> list[str]:
    snapped, triplets = _quantize(notes, bars)
    starts, ends = defaultdict(list), defaultdict(list)
    for note in snapped:
        starts[note[0]].append(note)
        ends[note[1]].append(note)
    edges = sorted({*starts, *ends})
    active: list[tuple[int, int, int]] = []
    out, i = [], 0
    for bar, length in bars:
        names = _FLATS if _at(keys, bar) in _FLAT_KEYS else _SHARPS
        beats, pos = [], bar
        while pos < bar + length:
            while i < len(edges) and edges[i] <= pos:
                active = [n for n in active if n[1] > edges[i]] + starts[edges[i]]
                i += 1
            end = min(bar + length, edges[i] if i < len(edges) else bar + length)
            held = {}
            for s, _, pitch in active:
                held[pitch] = max(s, held.get(pitch, s))
            for at, value in _pieces(pos, end, bar, triplets):
                chord = [f"{names[p % 12]}{p // 12 - 1}" + ("{t}" if s < at else "") for p, s in sorted(held.items())]
                beats.append(
                    f"{chord[0] if len(chord) == 1 else '(' + ' '.join(chord) + ')' if chord else 'r'}.{value}"
                )
            pos = end
        out.append(" ".join(beats))
    return out


def midi_to_alphatex(data: bytes) -> str:
    """Return the alphaTex score of a MIDI file. Raises ValueError when there is nothing to draw."""
    voices, meta = _read(data)
    if not voices:
        raise ValueError("the MIDI file has no notes")
    staves = list(voices.values())
    if len(staves) == 1:  # one track for both hands
        hands = [[n for n in staves[0] if n[2] >= 60], [n for n in staves[0] if n[2] < 60]]
        staves = [h for h in hands if h]
    bars = _bars(max(n[1] for v in staves for n in v) - 1, meta["ts"])

    lines = []
    for number, notes in enumerate(staves, 1):
        clef = "bass" if median(n[2] for n in notes) < 57 else "treble"
        lines += [f'\\track "{number}"', f"\\staff {{score}} \\instrument 19 \\clef {clef}"]
        last: dict[str, Any] = {}
        for (start, _), beats in zip(bars, _staff(notes, bars, meta["ks"]), strict=True):
            now = {k: _at(meta[k], start) for k in ("ts", "ks", "tempo")}
            head = ""
            if now["ts"] != last.get("ts"):
                head += "\\ts {} {} ".format(*now["ts"])
            if now["ks"] != last.get("ks"):
                key = now["ks"]
                head += f"\\ks {key[:-1] + 'minor' if key.endswith('m') else key} "
            if number == 1 and now["tempo"] != last.get("tempo"):
                head += f"\\tempo {now['tempo']} "
            last = now
            lines.append(f"{head}{beats} |")
        lines[-1] = lines[-1][:-2]
    return "\n".join(lines)
