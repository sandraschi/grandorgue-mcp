"""Tests for the ODF parser, MIDI map assignment and .cmb writing."""

from __future__ import annotations

import gzip
import hashlib
import os

from grandorgue_mcp.organ_def import (
    CONTROL_CHANNEL,
    STOP_CC_BASE,
    assign_midi,
    merge_cmb,
    organ_hash,
    parse_odf_text,
    write_midi_map,
)

ODF = """[Organ]
ChurchName=Test Kirche
NumberOfManuals=1
HasPedals=Y
NumberOfTremulants=1
Tremulant001=1
[Manual000]
Name=Pedal
NumberOfStops=1
Stop001=1
[Manual001]
Name=Hauptwerk
NumberOfStops=2
Stop001=2
Stop002=3
[Stop001]
Name=Subbass 16
[Stop002]
Name=Prinzipal 8
[Stop003]
Name=Oktave 4
[Tremulant001]
Name=Tremulant
"""


def test_parse_reads_real_stop_names_per_manual() -> None:
    org = parse_odf_text(ODF, "C:/x/test.organ")
    assert org.church_name == "Test Kirche"
    assert [m.name for m in org.manuals] == ["Pedal", "Hauptwerk"]
    assert [s.name for s in org.manuals[1].stops] == ["Prinzipal 8", "Oktave 4"]
    assert org.stop_count == 4
    assert org.manuals[0].is_pedal


def test_midi_map_is_unique_and_on_control_channel() -> None:
    org = parse_odf_text(ODF, "C:/x/test.organ")
    assign_midi(org)
    slots = [(c.channel, c.cc) for c in org.controls()]
    assert len(set(slots)) == len(slots)
    assert all(ch == CONTROL_CHANNEL for ch, _ in slots)
    assert min(cc for _, cc in slots) >= STOP_CC_BASE


def test_organ_hash_matches_sha1_of_utf16_with_terminator() -> None:
    path = "C:/x/Test.organ"
    key = os.path.normcase(os.path.abspath(path))
    expected = hashlib.sha1((key + "\0").encode("utf-16-le")).hexdigest().upper()
    assert organ_hash(path) == expected


def test_write_midi_map_creates_cp1252_cmb(tmp_path) -> None:
    odf = ODF.replace("Test Kirche", "Kirche Zur Schoenen Aussicht")
    org = parse_odf_text(odf, "C:/x/test.organ")
    assign_midi(org)
    out = write_midi_map(org, tmp_path)
    assert out.name.endswith("-0.cmb")
    text = gzip.decompress(out.read_bytes()).decode("cp1252")
    assert "NumberOfMIDIEvents" in text
    assert "ChurchName=Kirche Zur Schoenen Aussicht" in text


def test_merge_cmb_is_idempotent() -> None:
    org = parse_odf_text(ODF, "C:/x/test.organ")
    assign_midi(org)
    once = merge_cmb("", org)
    twice = merge_cmb(once, org)
    assert once == twice
