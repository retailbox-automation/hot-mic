"""Cut a recording into overlapping chunks in ONE ffmpeg job (one input, many outputs): locally or on a job queue.

Why chunks: on a whole 3-minute mp4 Ember's timestamps drift by tens of seconds in the second half (pbp run
2026-11-29: a PIN said at 158 s reported at 111 s, transcript times out of order); on 60-second clips they
were accurate. Offsets are exact because we cut with re-encoding at the planned times.
"""
from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from ember_core import media

from .detect import Chunk, plan_chunks

LANE = "CT2911-EMBER-HOTMIC"
CHUNK_S = 60.0
OVERLAP_S = 6.0


def cut_argv(src_rel: str, stem: str, spans: list[tuple[float, float]], out_prefix: str = "out/") -> list[str]:
    argv = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src_rel]
    for k, (a, b) in enumerate(spans):
        argv += ["-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                 f"{out_prefix}{stem}_c{k:02d}.mp4"]
    # the audio track for hotmic.listen (16 kHz mono PCM, sliced into windows in Python)
    argv += ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", f"{out_prefix}{stem}_audio.wav"]
    return argv


def plan(src: Path, duration: float, out_dir: Path, chunk_s: float = CHUNK_S, overlap_s: float = OVERLAP_S) -> dict:
    spans = plan_chunks(duration, chunk_s, overlap_s)
    remote = media.check_remote_dir(media.default_remote_dir(LANE))
    stem = src.stem
    q = shlex.quote
    rel_in = f"in/{stem}.mp4"
    steps = [["ssh", media.SSH_HOST, f"mkdir -p {q(remote + '/in')} {q(remote + '/out')}"],
             ["rsync", "-a", str(src.resolve()), f"{media.SSH_HOST}:{remote}/{rel_in}"],
             media.heavy_argv(cut_argv(rel_in, stem, spans), lane=LANE, timeout="20m", remote_dir=remote),
             ["rsync", "-a", "--include", f"{stem}_c*.mp4", "--include", f"{stem}_audio.wav", "--exclude", "*",
              f"{media.SSH_HOST}:{remote}/out/", str(out_dir) + "/"]]
    chunks = [Chunk(out_dir / f"{stem}_c{k:02d}.mp4", a, b - a) for k, (a, b) in enumerate(spans)]
    return {"steps": steps, "chunks": chunks, "spans": spans, "wav": out_dir / f"{stem}_audio.wav"}


def plan_local(src: Path, duration: float, out_dir: Path, chunk_s: float = CHUNK_S,
               overlap_s: float = OVERLAP_S) -> dict:
    """The same single ffmpeg job, run on this machine (no queue): for anyone running Hot Mic locally."""
    spans = plan_chunks(duration, chunk_s, overlap_s)
    stem = src.stem
    steps = [cut_argv(str(src.resolve()), stem, spans, out_prefix=str(out_dir.resolve()) + "/")]
    chunks = [Chunk(out_dir / f"{stem}_c{k:02d}.mp4", a, b - a) for k, (a, b) in enumerate(spans)]
    return {"steps": steps, "chunks": chunks, "spans": spans, "wav": out_dir / f"{stem}_audio.wav"}


def cut(src: Path, duration: float, out_dir: Path, *, heavy: bool = True, runner=subprocess.run,
        **kw) -> tuple[list[Chunk], Path]:
    """Returns the video chunks and the extracted audio track. heavy=True: one job on the remote job queue;
    heavy=False: local ffmpeg."""
    out_dir.mkdir(parents=True, exist_ok=True)
    p = plan(src, duration, out_dir, **kw) if heavy else plan_local(src, duration, out_dir, **kw)
    if all(c.path.exists() for c in p["chunks"]) and p["wav"].exists():
        return p["chunks"], p["wav"]
    for step in p["steps"]:
        r = runner(step, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"chunking failed at {step[0]}: {r.stderr[-400:]}")
    missing = [c.path.name for c in p["chunks"] if not c.path.exists()] + ([] if p["wav"].exists() else [p["wav"].name])
    if missing:
        raise RuntimeError(f"chunks not copied back: {missing}")
    return p["chunks"], p["wav"]
