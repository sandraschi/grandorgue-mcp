"""MIDI to alphaTex: the notation shown on the Player page."""

import io

import mido
import pytest
from fastapi.testclient import TestClient

from grandorgue_mcp import server
from grandorgue_mcp.midi_notation import midi_to_alphatex

TPB = 480


def _midi(*tracks: list[tuple[int, int, int]], meta: list[mido.MetaMessage] | None = None) -> bytes:
    """Each track is a list of (start, end, pitch) in ticks."""
    f = mido.MidiFile(ticks_per_beat=TPB)
    f.tracks.append(mido.MidiTrack(meta or []))
    for ch, notes in enumerate(tracks):
        events = sorted([(s, 1, p) for s, _, p in notes] + [(e, 0, p) for _, e, p in notes])
        track, now = mido.MidiTrack(), 0
        for tick, on, pitch in events:
            track.append(mido.Message("note_on", note=pitch, velocity=64 * on, channel=ch, time=tick - now))
            now = tick
        f.tracks.append(track)
    buf = io.BytesIO()
    f.save(file=buf)
    return buf.getvalue()


def _music(tex: str) -> list[list[str]]:
    """Beats of every bar of every track. A track has two header lines, then one line per bar."""
    tracks = [part.splitlines()[2:] for part in tex.replace("{tu 3}", "{tu3}").split("\\track")[1:]]
    return [[" ".join(b for b in bar.split() if "." in b) for bar in bars if bar.strip()] for bars in tracks]


def test_quarters_two_voices_and_clefs():
    high = [(i * TPB, (i + 1) * TPB, 72 + i) for i in range(4)]
    tex = midi_to_alphatex(_midi(high, [(0, 4 * TPB, 48)]))
    assert _music(tex) == [["C5.4 C#5.4 D5.4 D#5.4"], ["C3.1"]]
    assert "\\clef treble" in tex.split("\\track")[1]
    assert "\\clef bass" in tex.split("\\track")[2]


def test_note_over_the_barline_is_tied():
    tex = midi_to_alphatex(_midi([(3 * TPB, 5 * TPB, 72)], [(0, TPB, 48)]))
    assert _music(tex)[0] == ["r.2{d} C5.4", "C5{t}.4 r.2{d}"]


def test_triplets():
    t = TPB // 3
    tex = midi_to_alphatex(_midi([(i * t, (i + 1) * t, 72) for i in range(3)], [(0, TPB, 48)]))
    assert _music(tex)[0] == ["C5.8{tu3} C5.8{tu3} C5.8{tu3} r.2{d}"]


def test_short_gaps_between_played_notes_are_not_written_as_rests():
    tex = midi_to_alphatex(_midi([(i * TPB, i * TPB + 430, 72) for i in range(4)], [(0, TPB, 48)]))
    assert _music(tex)[0] == ["C5.4 C5.4 C5.4 C5.4"]


def test_detached_eighths_are_written_as_eighths():
    tex = midi_to_alphatex(_midi([(i * 240, i * 240 + 130, 72) for i in range(8)], [(0, TPB, 48)]))
    assert _music(tex)[0] == ["C5.8 " * 7 + "C5.16 r.16"]


def test_metre_key_and_tempo():
    meta = [
        mido.MetaMessage("time_signature", numerator=3, denominator=8),
        mido.MetaMessage("key_signature", key="Eb"),
        mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(80)),
    ]
    tex = midi_to_alphatex(_midi([(0, TPB // 2, 75)], [(0, 3 * TPB // 2, 48)], meta=meta))
    assert "\\ts 3 8" in tex and "\\ks Eb" in tex and "\\tempo 80" in tex
    assert _music(tex) == [["Eb5.8 r.8 r.8"], ["C3.4{d}"]]


def test_single_track_is_split_into_two_hands():
    tex = midi_to_alphatex(_midi([(0, 4 * TPB, 72), (0, 4 * TPB, 40)]))
    assert _music(tex) == [["C5.1"], ["E2.1"]]


@pytest.mark.parametrize("data", [b"not midi", b"", _midi()])
def test_unusable_file_is_a_value_error(data):
    with pytest.raises(ValueError):
        midi_to_alphatex(data)


def test_route(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_MIDI_DEPOT", tmp_path)
    (tmp_path / "ok.mid").write_bytes(_midi([(0, TPB, 72)], [(0, TPB, 48)]))
    (tmp_path / "bad.mid").write_bytes(b"not midi")
    client = TestClient(server.app)
    ok = client.get("/api/midi-depot/ok.mid/score")
    assert ok.status_code == 200 and "C5.4" in ok.json()["tex"]
    assert client.get("/api/midi-depot/bad.mid/score").status_code == 422
    assert client.get("/api/midi-depot/none.mid/score").status_code == 404
