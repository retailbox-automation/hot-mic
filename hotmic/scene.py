"""Picture jump inside a box: where the screen of an on-screen secret began.

The blur of a secret starts SCREEN_PAD seconds before the model's time, because the key can be visible earlier than the
model says. If the screen changed inside that margin, the earlier screen is another scene (invoices, numbers people
need), and the blur starts at the change. This module finds the change.

    scene_cut(src, t0, t1, (x, y, w, h)) -> time | None

The box is the blur rectangle in pixels, not the whole frame: participant tiles move all the time.
ffmpeg writes SCENE_FPS gray samples of the box (scaled down) as raw bytes; the jump is where the mean absolute
difference of two neighbouring samples is above SCENE_JUMP. Several jumps → the last one. The time returned is the
last sample BEFORE the jump (the change lies between that sample and the next): the blur may start up to one sample
early, never late.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

from ember_core import media

SCENE_FPS = 10.0     # samples per second inside the margin
SCENE_JUMP = 40.0    # mean absolute difference (0-255 gray) of neighbouring samples that counts as a jump; measured, see hotmic/README.md
SCENE_W = 160        # the box is scaled to at most this width before the difference is taken


def last_jump(samples: Sequence, t0: float, fps: float = SCENE_FPS, jump: float = SCENE_JUMP) -> float | None:
    """Pure: samples = equal-size gray arrays, the first one at t0, then every 1/fps. Time of the last sample before
    a jump (mean abs difference of neighbours above `jump`), or None."""
    last = None
    for k in range(1, len(samples)):
        d = float(np.abs(np.asarray(samples[k], dtype=np.int16) - np.asarray(samples[k - 1], dtype=np.int16)).mean())
        if d > jump:
            last = t0 + (k - 1) / fps
    return last


def diffs(samples: Sequence) -> list[float]:
    """Mean absolute difference of every pair of neighbouring samples (for choosing the threshold)."""
    return [float(np.abs(np.asarray(samples[k], dtype=np.int16) - np.asarray(samples[k - 1], dtype=np.int16)).mean())
            for k in range(1, len(samples))]


def sample_size(w: int, h: int) -> tuple[int, int]:
    sw = max(2, min(SCENE_W, w) // 2 * 2)
    sh = max(2, round(h * sw / w) // 2 * 2)
    return sw, sh


def sample_cmd(src: str, dst: str, t0: float, t1: float, box: tuple[int, int, int, int],
               fps: float = SCENE_FPS) -> list[str]:
    x, y, w, h = box
    sw, sh = sample_size(w, h)
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t0:.3f}", "-t", f"{max(t1 - t0, 0.1):.3f}",
            "-i", str(src), "-an", "-vf", f"fps={fps:g},crop={w}:{h}:{x}:{y},scale={sw}:{sh}:flags=area,format=gray",
            "-f", "rawvideo", str(dst)]


def read_samples(path: Path, box: tuple[int, int, int, int]) -> list[np.ndarray]:
    sw, sh = sample_size(box[2], box[3])
    raw = np.frombuffer(Path(path).read_bytes(), dtype=np.uint8)
    n = len(raw) // (sw * sh)
    return list(raw[: n * sw * sh].reshape(n, sh, sw))


class FfmpegSceneCut:
    """The detector for mask_and_check: one ffmpeg job per (recording, box), run through the queue (heavy=True) unless told
    otherwise. The job samples [t0, t1 + lookahead]; later questions about the same recording and box that fall inside
    that range (the re-check rounds, the second window after the model's time) are answered from the kept samples.
    A job that fails gives None (the blur then starts at the full margin: the safe side) and is counted in `failed`."""

    def __init__(self, work: Path, *, lane: str, heavy: bool = True, jump: float = SCENE_JUMP, fps: float = SCENE_FPS,
                 lookahead: float = 0.0, run: Callable = media.run):
        self.work, self.lane, self.heavy, self.jump, self.fps, self.run = Path(work), lane, heavy, jump, fps, run
        self.lookahead = lookahead
        self.kept: dict = {}          # (src, box) -> [(first sample time, samples or None for a failed job, last time)]
        self.failed = 0
        self.jobs = 0

    def _find(self, key, t0: float, t1: float):
        eps = 1e-6
        for first, samples, last in self.kept.get(key, []):
            if first - eps <= t0 and t1 <= last + eps:
                return first, samples
        return None

    def __call__(self, src, t0: float, t1: float, box) -> float | None:
        box = tuple(int(v) for v in box)
        key = (str(src), box)
        hit = self._find(key, t0, t1)
        if hit is None:
            end = t1 + self.lookahead
            self.work.mkdir(parents=True, exist_ok=True)
            dst = self.work / f"scene_{Path(src).stem}_{t0:.2f}_{box[0]}_{box[1]}_{box[2]}x{box[3]}.raw"
            samples = None
            try:
                self.jobs += 1
                self.run(sample_cmd(src, str(dst), t0, end, box, self.fps), lane=self.lane, timeout="10m", heavy=self.heavy)
                samples = read_samples(dst, box)
            except (subprocess.CalledProcessError, OSError, RuntimeError, ValueError):
                self.failed += 1
            finally:
                Path(dst).unlink(missing_ok=True)       # this detector's own temporary file, by explicit path
            last = t0 + (len(samples) - 1) / self.fps if samples else end
            self.kept.setdefault(key, []).append((t0, samples, last if samples else end))
            hit = (t0, samples)
        first, samples = hit
        if not samples:
            return None
        i0 = max(0, math.ceil((t0 - first) * self.fps - 1e-6))
        i1 = math.floor((t1 - first) * self.fps + 1e-6)
        return last_jump(samples[i0:i1 + 1], first + i0 / self.fps, self.fps, self.jump)
