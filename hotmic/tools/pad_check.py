"""OCR check of a clean copy, frame by frame, against the original (no model, numbers only).

    python -m hotmic.tools.pad_check --rec mtgD --set holdout --results RESULTS_DIR --base-out DIR --out OUT_DIR
                                     --lane NAME --work TMP

Per recording:
  (a) every moment from a - 1.5 s to b + 1.0 s of an on-screen finding, on the original and on the clean copy: does OCR
      read a piece of the value (4 characters or more)? The original is the control: if OCR cannot read the value there,
      the clean copy's silence proves nothing and the row says so;
  (b) numeric hard negatives of the recording (trap lines, e.g. an account line) that OCR reads on the original at a moment
      of a blur: is the line still readable on the clean copy? ("trap hit" = no longer readable);
  (c) the same two numbers for the clean copy of the base mask, only where the two masks differ (the blur lists are
      compared; equal lists mean the same ffmpeg command and the same output).
Only counts, times and "found / not found" are written; no value, no OCR text.
Frames come from one ffmpeg job per video on the queue (fps filter + tile); OCR is tesseract here.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from pathlib import Path

from PIL import Image

from .. import evaluate as E
from .. import mask as M
from ember_core import media

BEFORE, AFTER = 1.5, 1.0
TRAPS = {   # numeric hard negatives that can be on screen: every pattern must be found in one OCR line
    "pbp": [("Visa ending 4242", [r"ending", r"4242"])],
    "mtgA": [("order number", [r"4716"])],
    "mtgD": [("Account ending", [r"ending", r"2210"]), ("INV-2291 amount", [r"8,?250"]), ("INV-2304 amount", [r"1,?120"])],
    "awxH": [("masked account", [r"6132"]), ("sort code", [r"\b\d\d-\d\d-\d\d\b"])],
}


def norm(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.lower())


def ranges(blurs: list[dict], findings: list[dict], dur: float, fps: float) -> list[tuple[float, float]]:
    """Time ranges (on the 1/fps grid) to look at: every on-screen finding from a - BEFORE to b + AFTER."""
    g = 1.0 / fps
    out = []
    for b in blurs:
        f = findings[b["finding"]]
        lo = math.floor(max(0.0, float(f["start"]) - BEFORE) / g) * g
        hi = min(dur, math.ceil((float(f["end"]) + AFTER) / g) * g)
        out.append((lo, hi))
    out.sort()
    merged = []
    for lo, hi in out:
        if merged and lo <= merged[-1][1] + g / 2:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


def times_of(rs: list[tuple[float, float]], fps: float) -> list[float]:
    g = 1.0 / fps
    out = []
    for lo, hi in rs:
        k = round(lo / g)
        while k * g <= hi + 1e-6:
            out.append(round(k * g, 4))
            k += 1
    return out


def tile_cmd(src: str, dst: str, rs, fps: float, n: int, cols: int) -> list[str]:
    sel = "+".join(f"between(t,{lo - 0.1 / fps:.3f},{hi + 0.1 / fps:.3f})" for lo, hi in rs)
    rows = math.ceil(n / cols)
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-an", "-vf",
            f"fps={fps:g},select='{sel}',tile={cols}x{rows}", "-frames:v", "1", "-q:v", "2", str(dst)]


def get_frames(src: Path, rs, fps: float, frame_hw: tuple[int, int], work: Path, name: str, lane: str) -> list[Image.Image]:
    ts = times_of(rs, fps)
    h = frame_hw[1]
    cols = 1 if len(ts) * h <= 60000 else 2
    dst = work / f"{name}.tile.jpg"
    media.run(tile_cmd(str(src), str(dst), rs, fps, len(ts), cols), lane=lane, timeout="10m", heavy=True)
    Image.MAX_IMAGE_PIXELS = None                      # our own tile, tall on purpose
    big = Image.open(dst)
    w = frame_hw[0]
    out = []
    for k in range(len(ts)):
        c, r = k % cols, k // cols
        out.append(big.crop((c * w, r * h, (c + 1) * w, (r + 1) * h)).copy())
    return out                                           # the tile stays in work/ (own scratch folder) for a second look


def ocr(img: Image.Image, tmp: Path) -> list[dict]:
    """Words with boxes in frame pixels: tesseract on a 2x copy, psm 11 (sparse text)."""
    im = img.convert("L")
    k = 2 if im.width < 1600 else 1                       # a 1080p frame is read at its own size: text is large enough
    (im.resize((im.width * k, im.height * k), Image.LANCZOS) if k > 1 else im).save(tmp)
    r = subprocess.run(["nice", "-n", "10", "tesseract", str(tmp), "-", "--psm", "11", "tsv"], capture_output=True,
                       text=True, timeout=180, check=True)
    rows = r.stdout.splitlines()
    head = rows[0].split("\t")
    words = []
    for line in rows[1:]:
        c = dict(zip(head, line.split("\t")))
        if c.get("text", "").strip() and float(c["conf"]) >= 0:
            words.append({"text": c["text"], "conf": float(c["conf"]),
                          "box": [int(c["left"]) // k, int(c["top"]) // k, (int(c["left"]) + int(c["width"])) // k,
                                  (int(c["top"]) + int(c["height"])) // k],
                          "line": f'{c["block_num"]}.{c["par_num"]}.{c["line_num"]}'})
    tmp.unlink()
    return words


def value_words(words: list[dict], value: str, run: int = 4) -> list[dict]:
    """OCR words (one word at a time, 4+ characters) that hold a piece of the value of 4+ characters."""
    v = norm(value)
    grams = {v[i:i + run] for i in range(len(v) - run + 1)}
    return [w for w in words if len(norm(w["text"])) >= run and any(g in norm(w["text"]) for g in grams)]


def reads_value(words: list[dict], value: str, run: int = 4) -> bool:
    return bool(value_words(words, value, run))


def trap_line_ids(words: list[dict], traps: list) -> set:
    """Line ids of the lines that are numeric hard negatives (a piece of a card number can be part of one: 'ending 4242')."""
    lines: dict[str, list[str]] = {}
    for w in words:
        if w["conf"] >= 60:
            lines.setdefault(w["line"], []).append(w["text"])
    return {ln for ln, ws in lines.items() for _, pats in traps if all(re.search(p, " ".join(ws)) for p in pats)}


def overlaps(box, rect, pad=6) -> bool:
    return not (box[2] < rect[0] - pad or box[0] > rect[0] + rect[2] + pad or box[3] < rect[1] - pad or box[1] > rect[1] + rect[3] + pad)


def trap_lines(words: list[dict], pats: list[str]) -> bool:
    lines: dict[str, list[str]] = {}
    for w in words:
        if w["conf"] >= 60:
            lines.setdefault(w["line"], []).append(w["text"])
    return any(all(re.search(p, " ".join(ws)) for p in pats) for ws in lines.values())


def read_all(frames: list, ts: list[float], tmp: Path, cut: float | None) -> dict[int, list[dict]]:
    return {k: ocr(f, tmp.with_suffix(f".{k}.png")) for k, (f, t) in enumerate(zip(frames, ts))
            if cut is None or t < cut - 0.1}


def analyse(rec: str, blurs: list[dict], findings: list[dict], ts: list[float], orig_words: dict, clean_words: dict) -> dict:
    """Numbers for one clean copy against the original over the moments `ts` (OCR words per moment index)."""
    rows = []
    traps = TRAPS.get(rec, [])
    for k, t in enumerate(ts):
        if k not in orig_words or k not in clean_words:
            continue
        wo, wc = orig_words[k], clean_words[k]
        active = [b for b in blurs if b["start"] <= t <= b["end"]]
        row = {"t": t, "blurs_on": len(active), "value_read_original": [], "value_read_clean": [], "traps": [],
               "clean_inside_blur": [], "clean_outside_blur": []}
        skip = trap_line_ids(wc, traps)
        rects = [(b["x"], b["y"], b["w"], b["h"]) for b in active]
        for b in blurs:
            f = findings[b["finding"]]
            if float(f["start"]) - BEFORE <= t <= float(f["end"]) + AFTER:
                if reads_value(wo, f.get("value", "")):
                    row["value_read_original"].append(b["finding"])
                hits = [w for w in value_words(wc, f.get("value", "")) if w["line"] not in skip]
                if hits:
                    row["value_read_clean"].append(b["finding"])
                    inside = [w for w in hits if any(overlaps(w["box"], r) for r in rects)]
                    if inside:
                        row["clean_inside_blur"].append(b["finding"])
                    if len(inside) < len(hits):
                        row["clean_outside_blur"].append(b["finding"])
        if active:
            for label, pats in traps:
                if trap_lines(wo, pats):
                    row["traps"].append({"trap": label, "readable_in_clean": trap_lines(wc, pats)})
        rows.append(row)
    secrets_seen = sum(1 for r in rows if r["value_read_original"])
    return {"moments": len(rows), "moments_value_read_in_original": secrets_seen,
            "moments_value_read_in_clean": sum(1 for r in rows if r["value_read_clean"]),
            "trap_moments_seen": sum(len(r["traps"]) for r in rows),
            "trap_hits": sum(1 for r in rows for x in r["traps"] if not x["readable_in_clean"]),
            "trap_hit_times": sorted({r["t"] for r in rows for x in r["traps"] if not x["readable_in_clean"]}),
            "clean_read_times": [r["t"] for r in rows if r["value_read_clean"]],
            "moments_clean_inside_blur": sum(1 for r in rows if r["clean_inside_blur"]),
            "clean_inside_blur_times": [r["t"] for r in rows if r["clean_inside_blur"]],
            "moments_clean_outside_blur": sum(1 for r in rows if r["clean_outside_blur"]),
            "clean_outside_blur_times": [r["t"] for r in rows if r["clean_outside_blur"]], "rows": rows}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", required=True)
    ap.add_argument("--set", default="dev", choices=["dev", "holdout"])
    ap.add_argument("--results", type=Path, required=True, help="results/<tag>: <rec>.report.json and <rec>.mask.json of the pad run")
    ap.add_argument("--pad-out", type=Path, required=True, help="media/hotmic/out/<tag> of the pad run")
    ap.add_argument("--base-out", type=Path, help="folder with the base mask's <rec>.clean.mp4")
    ap.add_argument("--base-results", type=Path, help="results/<tag> of the base mask run (its <rec>.mask.json holds the blur list); "
                    "without it the base blur list is planned from the report with no detector")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--lane", required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--fps", type=float, default=2.0)
    a = ap.parse_args(argv)
    corpus = E.CORPUS / "holdout" if a.set == "holdout" else E.CORPUS
    rep = json.loads((a.results / f"{a.rec}.report.json").read_text())
    mk = json.loads((a.results / f"{a.rec}.mask.json").read_text())
    findings = [f for f in rep["findings"] if f["confirmed"]]
    pad_blur = mk["mask"]["blur"]
    bm = (a.base_results / f"{a.rec}.mask.json") if a.base_results else None
    base_blur = json.loads(bm.read_text())["mask"]["blur"] if bm is not None and bm.exists() else \
        M.plan(findings, rep["exit"]["t"], rep["duration"], *rep["frame"]).blur
    differ = [(b["finding"], round(b["start"], 2), round(p["start"], 2)) for b, p in zip(base_blur, pad_blur)
              if round(b["start"], 3) != round(p["start"], 3)]
    same_rects = [(b["x"], b["y"], b["w"], b["h"], b["end"]) for b in base_blur] == [(p["x"], p["y"], p["w"], p["h"], p["end"]) for p in pad_blur]
    a.work.mkdir(parents=True, exist_ok=True)
    a.out.mkdir(parents=True, exist_ok=True)
    fps = a.fps
    cut = mk["mask"].get("cut_at")
    rs = ranges(pad_blur, findings, rep["duration"], fps)
    ts = times_of(rs, fps)
    hw = tuple(rep["frame"])
    orig = get_frames(corpus / f"{a.rec}.mp4", rs, fps, hw, a.work, f"{a.rec}-orig", a.lane)
    pad_clean = get_frames(a.pad_out / mk["clean_copy"], rs, fps, hw, a.work, f"{a.rec}-pad", a.lane)
    ow = read_all(orig, ts, a.work / f"{a.rec}-o", cut)
    res = {"rec": a.rec, "fps": fps, "ranges": rs, "pad_blur_start_moved": differ, "rects_and_ends_equal": same_rects,
           "pad": analyse(a.rec, pad_blur, findings, ts, ow, read_all(pad_clean, ts, a.work / f"{a.rec}-p", cut))}
    if differ or not same_rects:
        bp = (a.base_out / mk["clean_copy"]) if a.base_out else None
        if bp is not None and bp.exists():
            base_clean = get_frames(bp, rs, fps, hw, a.work, f"{a.rec}-base", a.lane)
            res["base"] = analyse(a.rec, base_blur, findings, ts, ow, read_all(base_clean, ts, a.work / f"{a.rec}-b", cut))
        else:
            res["base"] = "base clean copy not found"
    else:
        res["base"] = "same blur list: same command, same output"
    (a.out / f"{a.rec}.check.json").write_text(json.dumps(res, indent=1))
    p = res["pad"]
    print(f"{a.rec}: moments {p['moments']} · value read in original {p['moments_value_read_in_original']} · in clean "
          f"{p['moments_value_read_in_clean']} (inside the blur {p['moments_clean_inside_blur']} {p['clean_inside_blur_times']}, outside "
          f"{p['moments_clean_outside_blur']} {p['clean_outside_blur_times']}) · traps seen {p['trap_moments_seen']} hit {p['trap_hits']} {p['trap_hit_times']}"
          f" · start moved {differ}", flush=True)
    if isinstance(res["base"], dict):
        b = res["base"]
        print(f"   base: value read in clean {b['moments_value_read_in_clean']} · traps seen {b['trap_moments_seen']} hit "
              f"{b['trap_hits']} {b['trap_hit_times']}", flush=True)


if __name__ == "__main__":
    main()
