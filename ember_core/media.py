"""ffmpeg helpers for preparing media before it goes to Ember.

Each `*_cmd` function only builds an argv list (pure, testable). `run()` executes it,
by default through `mini-heavy` (the shared heavy-job queue on the Mac mini), so that
cutting and re-encoding never load the main workstation. Inputs and outputs must live
inside the project folder (synced to the mini); paths are passed project-relative.
"""
from __future__ import annotations

import shlex
import shutil
import subprocess
from pathlib import Path

from .keys import PROJECT_DIR

FFMPEG = "ffmpeg"


def _base(src) -> list[str]:
    return [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src)]


def cut_cmd(src, dst, start: float, end: float, *, reencode: bool = True) -> list[str]:
    """Cut [start, end] seconds. Re-encoding gives frame-accurate edges."""
    if end <= start:
        raise ValueError("end must be after start")
    argv = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(start, 0):.3f}", "-i", str(src),
            "-t", f"{end - max(start, 0):.3f}"]
    return argv + ([] if reencode else ["-c", "copy"]) + [str(dst)]


def cut_around_cmd(src, dst, center: float, pad: float, **kw) -> list[str]:
    """A clip of ±pad seconds around `center` (clamped at 0)."""
    return cut_cmd(src, dst, max(center - pad, 0.0), center + pad, **kw)


def extract_audio_cmd(src, dst, *, sample_rate: int = 16000, mono: bool = True, mp3_kbps: int | None = None) -> list[str]:
    """mp4 → wav (16 kHz mono PCM) or mp3 when dst ends with .mp3."""
    argv = _base(src) + ["-vn", "-ar", str(sample_rate)] + (["-ac", "1"] if mono else [])
    if str(dst).lower().endswith(".mp3"):
        argv += ["-codec:a", "libmp3lame", "-b:a", f"{mp3_kbps or 32}k"]
    else:
        argv += ["-codec:a", "pcm_s16le"]
    return argv + [str(dst)]


def lower_bitrate_cmd(src, dst, *, audio_kbps: int = 32, video_kbps: int | None = None,
                      max_height: int | None = None, fps: int | None = None) -> list[str]:
    """Shrink a file before upload: lower audio/video bitrate, height and frame rate."""
    argv = _base(src)
    vf = []
    if max_height:
        vf.append(f"scale=-2:'min({max_height},ih)'")
    if fps:
        vf.append(f"fps={fps}")
    if vf:
        argv += ["-vf", ",".join(vf)]
    if video_kbps:
        argv += ["-b:v", f"{video_kbps}k"]
    if str(dst).lower().endswith(".mp3"):
        argv += ["-vn", "-codec:a", "libmp3lame"]
    argv += ["-b:a", f"{audio_kbps}k", str(dst)]
    return argv


def mute_cmd(src, dst, intervals: list[tuple[float, float]]) -> list[str]:
    """Silence audio in each [start, end] interval (e.g. a spoken secret); video is copied."""
    if not intervals:
        raise ValueError("no intervals")
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in intervals)
    argv = _base(src) + ["-af", f"volume=enable='{expr}':volume=0"]
    if str(src).lower().endswith(".mp4"):
        argv += ["-c:v", "copy"]
    return argv + [str(dst)]


def blur_cmd(src, dst, x: int, y: int, w: int, h: int, *, start: float | None = None, end: float | None = None,
             strength: int = 20) -> list[str]:
    """Blur a rectangle (x, y, w, h in pixels), optionally only between start and end seconds."""
    enable = f":enable='between(t,{start:.3f},{end:.3f})'" if start is not None and end is not None else ""
    # boxblur needs radius < half the smaller side (chroma planes are half size)
    r = max(1, min(strength, min(w, h) // 2 - 1))
    cr = max(0, min(r, min(w, h) // 4 - 1))
    fc = (f"[0:v]split[m][c];[c]crop={w}:{h}:{x}:{y},boxblur={r}:2:{cr}:2[b];"
          f"[m][b]overlay={x}:{y}{enable}[v]")
    return _base(src) + ["-filter_complex", fc, "-map", "[v]", "-map", "0:a?", "-c:a", "copy", str(dst)]


def _rel(arg: str) -> str:
    """Absolute paths inside the project become project-relative (valid on the mini too)."""
    try:
        p = Path(arg)
        if p.is_absolute():
            return str(p.resolve().relative_to(PROJECT_DIR))
    except (ValueError, OSError):
        pass
    return arg


def heavy_argv(argv: list[str], *, lane: str, timeout: str = "30m", project: str | None = None) -> list[str]:
    """Wrap an ffmpeg argv into a mini-heavy job (cwd = project folder on the mini)."""
    project = project or PROJECT_DIR.name
    cmd = " ".join(shlex.quote(_rel(a)) for a in argv)
    return ["mini-heavy", project, "--lane", lane, "--timeout", timeout, "--", cmd]


def run(argv: list[str], *, lane: str, heavy: bool = True, timeout: str = "30m", check: bool = True,
        runner=subprocess.run) -> subprocess.CompletedProcess:
    """Run an ffmpeg command; heavy=True (default) queues it on the mini via mini-heavy.

    heavy=False is for tiny local jobs only (a few seconds of audio)."""
    if heavy:
        if not shutil.which("mini-heavy") and runner is subprocess.run:
            raise RuntimeError("mini-heavy not found; heavy ffmpeg jobs must go through the mini queue")
        full = heavy_argv(argv, lane=lane, timeout=timeout)
        return runner(full, check=check, capture_output=True, text=True)
    return runner(argv, check=check, capture_output=True, text=True, cwd=str(PROJECT_DIR))


def in_project(path) -> bool:
    try:
        Path(path).resolve().relative_to(PROJECT_DIR)
        return True
    except ValueError:
        return False


__all__ = ["cut_cmd", "cut_around_cmd", "extract_audio_cmd", "lower_bitrate_cmd", "mute_cmd", "blur_cmd",
           "heavy_argv", "run", "in_project"]
