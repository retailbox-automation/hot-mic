"""Cut an MP3 into a clip by whole frames, without decoding or re-encoding.

Re-listening a ±15 s clip around every finding needs many small cuts. Doing them with ffmpeg
would spawn a process per clip and load the machine; slicing MP3 frames is pure byte copying.
Edges are snapped to frame boundaries (36 ms at 16 kHz MPEG-2, 26 ms at 44.1 kHz MPEG-1),
far below the ±15 s tolerance. The first frame of a clip may reference the bit reservoir of a
frame that was cut away; decoders handle that as a few ms of silence.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# bitrate tables (kbps) by [version_is_mpeg1][bitrate_index] for Layer III
_BR_V1 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
_BR_V2 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0]
_SR = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}  # by version id


@dataclass(frozen=True)
class Frame:
    offset: int
    size: int
    start_s: float
    dur_s: float


def _id3_size(buf: bytes) -> int:
    if buf[:3] != b"ID3" or len(buf) < 10:
        return 0
    s = buf[6:10]
    return 10 + ((s[0] & 0x7F) << 21 | (s[1] & 0x7F) << 14 | (s[2] & 0x7F) << 7 | (s[3] & 0x7F))


def parse_header(h: bytes):
    """Return (frame_size_bytes, samples, sample_rate) for a Layer III header, or None."""
    if len(h) < 4 or h[0] != 0xFF or (h[1] & 0xE0) != 0xE0:
        return None
    ver = (h[1] >> 3) & 0x3          # 3 = MPEG-1, 2 = MPEG-2, 0 = MPEG-2.5, 1 = reserved
    layer = (h[1] >> 1) & 0x3        # 1 = Layer III
    if ver == 1 or layer != 1:
        return None
    bri, sri, pad = (h[2] >> 4) & 0xF, (h[2] >> 2) & 0x3, (h[2] >> 1) & 0x1
    if bri in (0, 15) or sri == 3:
        return None
    sr = _SR[ver][sri]
    if ver == 3:
        br, samples = _BR_V1[bri] * 1000, 1152
        size = 144 * br // sr + pad
    else:
        br, samples = _BR_V2[bri] * 1000, 576
        size = 72 * br // sr + pad
    return size, samples, sr


def frames(buf: bytes) -> list[Frame]:
    """All audio frames of an MP3 byte string (ID3v2 tag and junk between frames skipped)."""
    out, done = [], 0          # time from an integer sample count: no float drift over long files
    i = _id3_size(buf)
    n = len(buf)
    while i + 4 <= n:
        p = parse_header(buf[i:i + 4])
        if p is None or i + p[0] > n:
            i += 1
            continue
        size, samples, sr = p
        nxt = i + size
        # require the next header to be valid too (or end of file) to avoid false syncs in payload
        if nxt + 4 <= n and parse_header(buf[nxt:nxt + 4]) is None:
            i += 1
            continue
        out.append(Frame(i, size, done / sr, samples / sr))
        done += samples
        i = nxt
    return out


def duration(path: str | Path) -> float:
    fr = frames(Path(path).read_bytes())
    return fr[-1].start_s + fr[-1].dur_s if fr else 0.0


def cut_bytes(buf: bytes, start: float, end: float) -> tuple[bytes, float, float]:
    """Frames overlapping [start, end] → (bytes, actual_start_s, actual_end_s)."""
    if end <= start:
        raise ValueError("end must be after start")
    sel = [f for f in frames(buf) if f.start_s + f.dur_s > max(start, 0.0) and f.start_s < end]
    # skip a leading Xing/Info frame of the source if it falls in the clip (it carries no audio)
    sel = [f for f in sel if b"Xing" not in buf[f.offset:f.offset + 64] and b"Info" not in buf[f.offset:f.offset + 64]]
    if not sel:
        return b"", start, start
    data = b"".join(buf[f.offset:f.offset + f.size] for f in sel)
    return data, sel[0].start_s, sel[-1].start_s + sel[-1].dur_s


def cut(src: str | Path, dst: str | Path, start: float, end: float) -> tuple[float, float]:
    data, a, b = cut_bytes(Path(src).read_bytes(), start, end)
    if not data:
        raise ValueError(f"no frames in [{start}, {end}] of {src}")
    Path(dst).write_bytes(data)
    return a, b


def cut_around(src, dst, center: float, pad: float = 15.0) -> tuple[float, float]:
    return cut(src, dst, max(center - pad, 0.0), center + pad)
