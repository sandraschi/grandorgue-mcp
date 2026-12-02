"""Tests for GrandOrgue config MIDI input injection."""

from grandorgue_mcp.go_process import add_midi_input_device

BASE = (
    "[General]\nBitsPerSample=24\n\n"
    "[MIDIIn]\nCount=2\n"
    "Device001=winmm: loopMIDI Port\nDevice001ApiName=winmm\nDevice001Enabled=Y\n"
    "Device001PortName=Rt\nDevice001RegEx=winmm: loopMIDI Port\nDevice001Shift=0\n"
    "Device002=winmm: Impact GX61\nDevice002ApiName=winmm\nDevice002Enabled=Y\n"
    "Device002PortName=Rt\nDevice002RegEx=winmm: Impact GX61\nDevice002Shift=0\n\n"
    "[MIDIOut]\nCount=0\n"
)


def test_adds_device_with_nonzero_count() -> None:
    out, changed = add_midi_input_device(BASE)
    assert changed
    assert "Count=3" in out
    assert "Device003=winmm: Organ Bridge In\n" in out
    assert "Device003Enabled=Y" in out
    assert out.index("Device003=") < out.index("[MIDIOut]")
    assert "\n\n[MIDIOut]" in out


def test_idempotent() -> None:
    once, _ = add_midi_input_device(BASE)
    twice, changed = add_midi_input_device(once)
    assert not changed
    assert twice == once


def test_enables_disabled_device() -> None:
    text = BASE.replace("Count=2", "Count=3").replace(
        "\n[MIDIOut]",
        "Device003=winmm: Organ Bridge In\nDevice003Enabled=N\n\n[MIDIOut]",
    )
    out, changed = add_midi_input_device(text)
    assert changed
    assert "Device003Enabled=Y" in out
    assert "Count=3" in out


def test_preserves_crlf() -> None:
    out, changed = add_midi_input_device(BASE.replace("\n", "\r\n"))
    assert changed
    assert "\r\n" in out
    assert "\n" not in out.replace("\r\n", "")


def test_no_midiin_section_is_noop() -> None:
    text = "[General]\nA=1\n"
    assert add_midi_input_device(text) == (text, False)


def test_go_ignores_ports_named_after_itself() -> None:
    from grandorgue_mcp.go_process import MCP_MIDI_PORT
    from grandorgue_mcp.settings_store import _defaults, go_ignores_port

    assert go_ignores_port("GrandOrgue MCP In")
    assert not go_ignores_port(MCP_MIDI_PORT)
    d = _defaults()
    assert not go_ignores_port(d.midi_input_port)
    assert not go_ignores_port(d.midi_output_port)
