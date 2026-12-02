"""Mask every held recording of an evaluation run and re-check the clean copy (no new detection).

    python -m hotmic.tools.maskall --tag v10-abc1234 [--set holdout] [--only mtgA pbp]

For each <rec>.report.json in results/<tag>/ with verdict "hold": the same mask_and_check() that
`python -m hotmic check` uses (ffmpeg makes the clean copy, Ember re-listens to every muted span and re-reads
every blurred frame, the mask widens while anything is still there). Writes results/<tag>/<rec>.mask.json and
results/<tag>/MASK.md; clean copies go to media/hotmic/out/<tag>/ (outside git).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .. import evaluate as E
from .. import mask as M
from .. import scan as S
from .. import scene as SC


def summarize(tag: str, rows: list[dict]) -> str:
    lines = [f"# Mask + re-check — {tag}", "",
             f"**{sum(r['clean'] for r in rows)} of {len(rows)} held recordings clean after the re-check** · "
             f"widened in {sum(r['widened'] for r in rows)} · re-check Ember ${sum(r['usd'] for r in rows):.4f}", "",
             "| rec | rounds | clean | widened | re-check calls | $ | actions |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['rec']} | {r['rounds']} | {'yes' if r['clean'] else 'NO'} | {'yes' if r['widened'] else '—'} "
                     f"| {r['calls']} | {r['usd']:.5f} | {'; '.join(r['actions'])} |")
    return "\n".join(lines) + "\n"


def row(rec: str, rep: dict) -> dict:
    mc = rep.get("mask_check") or {}
    log = mc.get("log", [])
    calls = sum(len(e.get("heard", [])) + len(e.get("seen", [])) for e in log)
    usd = sum(x.get("usd", 0) for e in log for x in e.get("heard", []) + e.get("seen", []))
    return {"rec": rec, "rounds": mc.get("rounds", 0), "clean": bool(mc.get("clean_of_secrets")),
            "widened": any(e.get("leaks") for e in log), "calls": calls, "usd": usd,
            "actions": rep["mask"]["actions"]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--set", default="dev", choices=["dev", "holdout"])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--media-lane", help="queue lane / remote folder name for the ffmpeg jobs (default: the Hot Mic lane); "
                    "a second run alongside another one needs its own, or both write the same remote files")
    ap.add_argument("--no-scene-cut", action="store_true", help="blur starts at a - SCREEN_PAD always (the old rule)")
    ap.add_argument("--proof-dir", type=Path, help="also write <rec>.final-report.json, <rec>-mask-check.json and "
                    "before/after frames + muted-span levels (tools.proof) there")
    a = ap.parse_args(argv)
    if a.media_lane:
        S.MEDIA_LANE = a.media_lane
    corpus = E.CORPUS / "holdout" if a.set == "holdout" else E.CORPUS
    truth = json.loads((E.HERE / "data" / ("holdout/canaries.json" if a.set == "holdout" else "canaries.json")).read_text())
    res_dir = E.RESULTS / a.tag
    out_dir = E.PROJECT_DIR / "media" / "hotmic" / "out" / a.tag
    (out_dir / "work").mkdir(parents=True, exist_ok=True)
    ember = S.default_client()
    rows = []
    detector = None if a.no_scene_cut else SC.FfmpegSceneCut(out_dir / "work", lane=S.MEDIA_LANE, lookahead=M.SCENE_AHEAD)
    for rec in truth["recordings"]:
        if a.only and rec not in a.only:
            continue
        rp = res_dir / f"{rec}.report.json"
        if not rp.exists():
            continue
        rep = json.loads(rp.read_text())
        mp = res_dir / f"{rec}.mask.json"
        if rep["verdict"] != "hold":
            continue
        path = corpus / f"{rec}.mp4"
        if not path.exists():
            path = E.SRC / f"{rec}.mp4"
        if mp.exists():
            rep.update(json.loads(mp.read_text()))
        else:
            S.mask_and_check(ember, path, rep, out_dir, heavy=True, work=out_dir / "work", scene_cut=detector)
            mp.write_text(json.dumps({k: rep[k] for k in ("mask", "mask_check", "clean_copy", "verdict")},
                                     indent=1, ensure_ascii=False))
        rows.append(row(rec, rep))
        if a.proof_dir:
            from . import proof as P
            a.proof_dir.mkdir(parents=True, exist_ok=True)
            (a.proof_dir / f"{rec}.final-report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
            (a.proof_dir / f"{rec}-mask-check.json").write_text(json.dumps(rep["mask_check"], indent=1))
            P.main(a.proof_dir / f"{rec}.final-report.json", path, out_dir / rep["clean_copy"], a.proof_dir)
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    (res_dir / "MASK.md").write_text(summarize(a.tag, rows))
    print(summarize(a.tag, rows))


if __name__ == "__main__":
    main()
