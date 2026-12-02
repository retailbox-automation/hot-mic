"""Proof that the mask was applied: before/after frames at each blur, audio level in each muted span,
and the clean copy's length vs the cut point. ffmpeg runs through ember_core.media; numbers are computed here.

    python -m hotmic.tools.proof <report.json> <original.mp4> <clean.mp4> <proof_dir>
"""
from __future__ import annotations

import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

from ember_core import media

from .frames import grid_cmd

LANE = "CT2911-EMBER-HOTMIC"


def audio_cmd(src: str, dst: str) -> list[str]:
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000",
            "-c:a", "pcm_s16le", dst]


def rms(wav: Path, a: float, b: float) -> float:
    with wave.open(str(wav)) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    seg = x[int(a * sr):int(b * sr)]
    return float(np.sqrt(np.mean(seg ** 2))) if len(seg) else float("nan")


def duration(p: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(p)], check=True, capture_output=True, text=True).stdout.strip())


def main(report: Path, orig: Path, clean: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    rep = json.loads(report.read_text())
    m = rep["mask"]
    res = {"source": orig.name, "clean": clean.name, "actions": m["actions"], "blur_frames": [], "mute": []}
    times = [round((b["start"] + b["end"]) / 2, 2) for b in m["blur"]]
    if m.get("cut_at"):
        times.append(round(m["cut_at"] - 1.5, 2))   # the last moment kept
    for name, src in (("before", orig), ("after", clean)):
        if times:
            dst = out / f"{orig.stem}-{name}.jpg"
            ts = times if len(times) > 1 else times * 2
            media.run(grid_cmd(str(src), str(dst), ts, cols=min(2, len(ts)), width=960), lane=LANE, timeout="10m")
            res["blur_frames"].append(dst.name)
    if m["mute"]:
        wa, wb = out / f"{orig.stem}-before.wav", out / f"{orig.stem}-after.wav"
        media.run(audio_cmd(str(orig), str(wa)), lane=LANE, timeout="10m")
        media.run(audio_cmd(str(clean), str(wb)), lane=LANE, timeout="10m")
        for a, b in m["mute"]:
            res["mute"].append({"span": [a, b], "rms_before": round(rms(wa, a, b), 5),
                                "rms_after": round(rms(wb, a, b), 5)})
        res["wav_after"] = str(wb)       # kept for the re-listen check; wav files are git-ignored
    res["duration_before"], res["duration_after"] = duration(orig), duration(clean)
    res["cut_at"] = m.get("cut_at")
    (out / f"{orig.stem}-proof.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*(Path(a) for a in sys.argv[1:5]))
