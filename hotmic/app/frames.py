"""Real frames for the screen: for every moment a frame of the original and the same moment in the clean copy.

On-screen secrets are shown as a close crop around the blurred area (the same pixels before and after);
spoken secrets and the cut tail show the whole frame. Frames are grabbed with one ffmpeg job per video
(a one-column grid, then cut apart with Pillow), so a check adds two short ffmpeg runs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PIL import Image

from ember_core import media

from ..tools.frames import grid_cmd
from .page import moments

ASPECT = 16 / 10
Grab = Callable[[str, list[float]], list[Image.Image]]   # ("original"|"clean", times) -> frames


def plan(rep: dict) -> dict:
    """{"thumb": t, "moments": [{"before": t, "after": t|None, "rect": (x, y, w, h)|None}]} in seconds/pixels."""
    dur = float(rep["duration"])
    cut = (rep.get("mask") or {}).get("cut_at")
    blur = (rep.get("mask") or {}).get("blur") or []
    out = []
    for m in moments(rep):
        mid = round((m["start"] + m["end"]) / 2, 2)
        if m["mod"] == "after_guest":
            out.append({"before": round(min(dur - 0.3, m["start"] + 3.0), 2),
                        "after": round(max(0.0, m["start"] - 0.4), 2), "rect": None})
            continue
        rect = None
        if m["mod"] == "screen":
            rs = [b for b in blur if b.get("finding") in m["ci"]]
            if rs:
                x0 = min(b["x"] for b in rs)
                y0 = min(b["y"] for b in rs)
                x1 = max(b["x"] + b["w"] for b in rs)
                y1 = max(b["y"] + b["h"] for b in rs)
                rect = (x0, y0, x1 - x0, y1 - y0)
        after = None if (cut is not None and mid >= cut) else mid
        out.append({"before": mid, "after": after, "rect": rect})
    return {"thumb": round(min(1.0, dur / 2), 2), "moments": out}


def crop_box(rect, frame_w: int, frame_h: int, pad: float = 0.12) -> tuple[int, int, int, int]:
    """A 16:10 box around rect with some context, inside the frame."""
    x, y, w, h = rect
    cx, cy = x + w / 2, y + h / 2
    bw = max(w * (1 + 2 * pad), h * (1 + 2 * pad) * ASPECT, frame_w * 0.25)
    bw = min(bw, frame_w, frame_h * ASPECT)
    bh = bw / ASPECT
    x0 = min(max(0, cx - bw / 2), frame_w - bw)
    y0 = min(max(0, cy - bh / 2), frame_h - bh)
    return int(x0), int(y0), int(x0 + bw), int(y0 + bh)


def _save(im: Image.Image, path: Path, rect=None, width: int = 640) -> None:
    if rect:
        im = im.crop(crop_box(rect, im.width, im.height))
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    im.convert("RGB").save(path, quality=88)


def build(rep: dict, out_dir: Path, grab: Grab) -> dict:
    """Write frames/thumb.jpg and frames/m<k>_before|after.jpg; return their paths relative to out_dir."""
    fdir = out_dir / "frames"
    fdir.mkdir(parents=True, exist_ok=True)
    p = plan(rep)
    orig_t = [p["thumb"]] + [m["before"] for m in p["moments"]]
    clean_t = [m["after"] for m in p["moments"] if m["after"] is not None]
    orig = grab("original", orig_t)
    clean = grab("clean", clean_t) if clean_t else []
    _save(orig[0], fdir / "thumb.jpg", width=480)
    res, ci = {"thumb": "frames/thumb.jpg", "moments": []}, 0
    for k, m in enumerate(p["moments"]):
        item = {}
        _save(orig[k + 1], fdir / f"m{k}_before.jpg", m["rect"])
        item["before"] = f"frames/m{k}_before.jpg"
        if m["after"] is not None:
            _save(clean[ci], fdir / f"m{k}_after.jpg", m["rect"])
            item["after"] = f"frames/m{k}_after.jpg"
            ci += 1
        res["moments"].append(item)
    return res


def ffmpeg_grab(original: Path, clean: Path | None, work: Path, *, width: int, heavy: bool, lane: str) -> Grab:
    """Grab frames with ffmpeg: one job per video (local, or the job queue when heavy=True)."""
    def grab(which: str, times: list[float]) -> list[Image.Image]:
        src = original if which == "original" else clean
        ts = times if len(times) > 1 else times * 2
        grid = work / f"{src.stem}.{which}.grid.jpg"
        media.run(grid_cmd(str(src), str(grid), ts, cols=1, width=width), lane=lane, timeout="10m", heavy=heavy)
        big = Image.open(grid)
        th = big.height // len(ts)
        return [big.crop((0, k * th, big.width, (k + 1) * th)) for k in range(len(times))]
    return grab
