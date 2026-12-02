"""Neighbour-sample differences inside the blur box of every on-screen finding, around the model's time.

    python -m hotmic.tools.scene_calib --reports DIR [--set holdout] --recs pbp nc1 --out OUT.json --lane NAME

For each on-screen finding of DIR/<rec>.report.json: the blur rectangle (as the mask plan draws it), one ffmpeg job
through the queue (the box, SCENE_FPS samples a second, from a - BEFORE to a + AFTER), then the mean absolute
difference of every pair of neighbours. Only numbers are written. The threshold SCENE_JUMP in scene.py is chosen
from this output.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .. import evaluate as E
from .. import mask as M
from .. import scene as SC
from ember_core import media


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", type=Path, required=True)
    ap.add_argument("--set", default="dev", choices=["dev", "holdout"])
    ap.add_argument("--recs", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--lane", required=True)
    ap.add_argument("--before", type=float, default=8.0)
    ap.add_argument("--after", type=float, default=2.0)
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args(argv)
    corpus = E.CORPUS / "holdout" if a.set == "holdout" else E.CORPUS
    a.work.mkdir(parents=True, exist_ok=True)
    rows = json.loads(a.out.read_text()) if a.out.exists() else []
    done = {(r["rec"], r["finding"]) for r in rows}
    for rec in a.recs:
        rep = json.loads((a.reports / f"{rec}.report.json").read_text())
        conf = [f for f in rep["findings"] if f["confirmed"]]
        mp = M.plan(conf, rep["exit"]["t"], rep["duration"], *rep["frame"])
        for b in mp.blur:
            i = b["finding"]
            if (rec, i) in done:
                continue
            f = conf[i]
            t0 = max(0.0, float(f["start"]) - a.before)
            t1 = min(rep["duration"], float(f["start"]) + a.after)
            box = (b["x"], b["y"], b["w"], b["h"])
            dst = a.work / f"calib_{rec}_{i}.raw"
            media.run(SC.sample_cmd(str(corpus / f"{rec}.mp4"), str(dst), t0, t1, box), lane=a.lane, timeout="10m", heavy=True)
            d = SC.diffs(SC.read_samples(dst, box))
            dst.unlink()
            rows.append({"rec": rec, "finding": i, "kind": f["kind"], "a": f["start"], "box_px": list(box), "t0": t0,
                         "fps": SC.SCENE_FPS, "diffs": [round(x, 3) for x in d]})
            a.out.write_text(json.dumps(rows))
            print(rec, i, f["kind"], "a=%.1f" % f["start"], "n=%d" % len(d), "max=%.1f" % max(d or [0]), flush=True)


if __name__ == "__main__":
    main()
