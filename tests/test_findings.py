"""Offline tests for the platform-finding reproduction (no network, no ffmpeg)."""
import pytest

from findings.timecode_drift import mp3slice
from findings.timecode_drift.repro import parse_t

# MPEG-2 Layer III, 32 kbps, 16 kHz, no CRC, no padding: FF F3 48 C4 -> 144-byte frames of 36 ms
HDR = bytes([0xFF, 0xF3, 0x48, 0xC4])


def synth_mp3(n_frames: int, id3: bool = True) -> bytes:
    body = b"".join(HDR + bytes([i % 251]) * 140 for i in range(n_frames))
    tag = b"ID3\x03\x00\x00\x00\x00\x00\x0a" + b"\x00" * 10 if id3 else b""
    return tag + body


def test_parse_header_mpeg2_l3():
    assert mp3slice.parse_header(HDR) == (144, 576, 16000)
    assert mp3slice.parse_header(b"\x00\x00\x00\x00") is None


def test_frames_and_duration(tmp_path):
    p = tmp_path / "a.mp3"
    p.write_bytes(synth_mp3(1000))
    assert len(mp3slice.frames(p.read_bytes())) == 1000
    assert mp3slice.duration(p) == pytest.approx(36.0, abs=1e-6)


def test_cut_is_frame_exact_and_bytes_preserved(tmp_path):
    src, dst = tmp_path / "a.mp3", tmp_path / "c.mp3"
    buf = synth_mp3(1000)
    src.write_bytes(buf)
    a, b = mp3slice.cut(src, dst, 10.0, 20.0)
    assert a <= 10.0 < a + 0.036 and b >= 20.0 > b - 0.036
    out = dst.read_bytes()
    assert len(out) % 144 == 0 and out in buf
    assert mp3slice.duration(dst) == pytest.approx(b - a, abs=1e-6)


def test_cut_empty_range_raises(tmp_path):
    src = tmp_path / "a.mp3"
    src.write_bytes(synth_mp3(10))
    with pytest.raises(ValueError):
        mp3slice.cut(src, tmp_path / "c.mp3", 100, 110)


def test_parse_t_variants():
    assert parse_t("01:02") == 62
    assert parse_t("1:01:02") == 3662
    assert parse_t(75) == 75
    assert parse_t("0:12.5") == 12.5
    assert parse_t("n/a") is None


def test_real_drift_file_is_the_10_minute_marker_file():
    from pathlib import Path
    import json
    here = Path(mp3slice.__file__).parent
    assert mp3slice.duration(here / "drift_test.mp3") == pytest.approx(600, abs=1)
    assert len(json.loads((here / "markers.json").read_text())) == 15
