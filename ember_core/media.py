"""ffmpeg helpers for preparing media before it goes to Ember.

Each `*_cmd` function only builds an argv list (pure, testable). `run()` executes it:
heavy=False runs ffmpeg on this machine; heavy=True sends it to a remote job queue over ssh
(the command's input files are copied to a per-lane folder there, the job runs, the output is
copied back) so that long encodes never load the workstation.
"""
from __future__ import annotations

import os
import posixpath
import re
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


# ---- running on the remote job queue (heavy=True) -------------------------
# The project folder is not synced to the queue host, so a heavy job works in its own folder
# there: inputs are copied in with rsync, the job runs with --cwd <remote_dir>, outputs are
# copied back. Nothing but the command's own input files leaves this machine.
SSH_HOST = "mini"
MINI_HEAVY = "mini-heavy"
REMOTE_HOME = os.environ.get("EMBER_REMOTE_HOME", str(Path.home()))
REMOTE_LANES = f"{REMOTE_HOME}/lanes"
REMOTE_PREFIX = "2026-11-29-ember-"
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")
_FORBIDDEN_INPUT = ("/spend/", "/.git/", "/trace/", ".ember-vault.json", "/.env", ".pem", ".key")


def default_remote_dir(lane: str) -> str:
    return f"{REMOTE_LANES}/{REMOTE_PREFIX}{_SAFE.sub('-', lane).strip('-').lower() or 'lane'}"


def check_remote_dir(remote_dir: str) -> str:
    """Only a direct child of ~/lanes/ with a plain name; anything else is refused."""
    p = posixpath.normpath(remote_dir)
    name = posixpath.basename(p)
    if (p != remote_dir.rstrip("/") or posixpath.dirname(p) != REMOTE_LANES or not name
            or name in (".", "..") or _SAFE.search(name) or not name[0].isalnum()):
        raise ValueError(f"remote_dir must be {REMOTE_LANES}/<plain-name>: {remote_dir!r}")
    return p


def _split_io(argv: list[str]) -> tuple[list[int], int]:
    """Indexes of input files (after -i) and of the output (last argument)."""
    ins = [i + 1 for i, a in enumerate(argv[:-1]) if a == "-i"]
    if not ins:
        raise ValueError("no -i input in the command")
    return ins, len(argv) - 1


DEFAULT_MEM_GB = 1.0   # memory estimate for the queue's admission gate; cutting, muting and audio extraction stay well below


def heavy_argv(argv: list[str], *, lane: str, timeout: str = "30m", remote_dir: str | None = None,
               project: str | None = None, mem_gb: float = DEFAULT_MEM_GB) -> list[str]:
    """Queue job for an argv whose paths are already relative to remote_dir."""
    remote_dir = check_remote_dir(remote_dir or default_remote_dir(lane))
    project = project or PROJECT_DIR.name
    cmd = " ".join(shlex.quote(a) for a in argv)
    return [MINI_HEAVY, project, "--lane", lane, "--timeout", timeout, "--mem-gb", f"{float(mem_gb):g}",
            "--cwd", remote_dir, "--no-sync-wait", "--", cmd]


def plan_remote(argv: list[str], *, lane: str, remote_dir: str | None = None, timeout: str = "30m",
                local_out_dir: str | Path | None = None, mem_gb: float = DEFAULT_MEM_GB) -> dict:
    """Pure: every command a heavy run will execute, in order (used by run() and the tests)."""
    remote_dir = check_remote_dir(remote_dir or default_remote_dir(lane))
    ins, out_i = _split_io(argv)
    remote_argv = list(argv)
    uploads = []
    for n, i in enumerate(ins):
        src = Path(argv[i]).expanduser().resolve()
        s = str(src)
        if any(f in s for f in _FORBIDDEN_INPUT):
            raise ValueError(f"refusing to copy {src.name}: path looks like logs, keys or git data")
        name = f"in{n}_{_SAFE.sub('_', src.name)}"
        uploads.append((s, f"in/{name}"))
        remote_argv[i] = f"in/{name}"
    out_local = Path(argv[out_i]).expanduser()
    out_name = _SAFE.sub("_", out_local.name)
    remote_argv[out_i] = f"out/{out_name}"
    dest_dir = Path(local_out_dir).expanduser() if local_out_dir else out_local.resolve().parent
    q = shlex.quote
    steps = [["ssh", SSH_HOST, f"mkdir -p {q(remote_dir + '/in')} {q(remote_dir + '/out')}"]]
    steps += [["rsync", "-a", src, f"{SSH_HOST}:{remote_dir}/{dst}"] for src, dst in uploads]
    steps.append(heavy_argv(remote_argv, lane=lane, timeout=timeout, remote_dir=remote_dir, mem_gb=mem_gb))
    steps.append(["rsync", "-a", f"{SSH_HOST}:{remote_dir}/out/{out_name}", str(dest_dir / out_local.name)])
    return {"remote_dir": remote_dir, "steps": steps, "local_output": str(dest_dir / out_local.name),
            "remote_argv": remote_argv}


def run(argv: list[str], *, lane: str, heavy: bool = True, timeout: str = "30m", check: bool = True,
        remote_dir: str | None = None, local_out_dir: str | Path | None = None,
        runner=subprocess.run, mem_gb: float = DEFAULT_MEM_GB) -> subprocess.CompletedProcess:
    """Run an ffmpeg command. heavy=True (default): copy inputs to the queue host, queue the job in
    remote_dir, copy the output back (to local_out_dir or next to the given output).

    heavy=False is for tiny local jobs only (a few seconds of audio). Call cleanup_remote() when
    the lane no longer needs its folder on the queue host."""
    if not heavy:
        return runner(argv, check=check, capture_output=True, text=True, cwd=str(PROJECT_DIR))
    if runner is subprocess.run and not shutil.which(MINI_HEAVY):
        raise RuntimeError(f"{MINI_HEAVY} not found: use heavy=False to run ffmpeg on this machine")
    plan = plan_remote(argv, lane=lane, remote_dir=remote_dir, timeout=timeout, local_out_dir=local_out_dir,
                       mem_gb=mem_gb)
    Path(plan["local_output"]).parent.mkdir(parents=True, exist_ok=True)
    last = None
    for step in plan["steps"]:
        last = runner(step, check=False, capture_output=True, text=True)
        if last.returncode != 0:
            if check:
                raise subprocess.CalledProcessError(last.returncode, step, last.stdout, last.stderr)
            return last
    return last


def cleanup_remote(remote_dir: str | None = None, *, lane: str | None = None,
                   runner=subprocess.run) -> subprocess.CompletedProcess:
    """Delete this lane's folder on the queue host: one explicit, prefix-checked path under ~/lanes/."""
    if not remote_dir and not lane:
        raise ValueError("give remote_dir or lane")
    p = check_remote_dir(remote_dir or default_remote_dir(lane))
    if not posixpath.basename(p).startswith(REMOTE_PREFIX):
        raise ValueError(f"only folders named {REMOTE_PREFIX}* are removed: {p}")
    return runner(["ssh", SSH_HOST, f"rm -rf -- {shlex.quote(p)}"], check=True, capture_output=True, text=True)


def in_project(path) -> bool:
    try:
        Path(path).resolve().relative_to(PROJECT_DIR)
        return True
    except ValueError:
        return False


__all__ = ["cut_cmd", "cut_around_cmd", "extract_audio_cmd", "lower_bitrate_cmd", "mute_cmd", "blur_cmd",
           "heavy_argv", "plan_remote", "run", "cleanup_remote", "default_remote_dir", "check_remote_dir",
           "in_project"]
