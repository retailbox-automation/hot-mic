"""Score Hot Mic against the planted canaries.

    python -m hotmic.evaluate run  --tag v1      # scan every corpus recording (Ember), write results/<tag>/
    python -m hotmic.evaluate score --tag v1     # recall, false positives per hour, per-canary table

A canary counts as found when a CONFIRMED finding of the same modality (spoken vs on screen) overlaps its
time span with ±TOL seconds; an after_guest canary counts when the computed exit time is within ±EXIT_TOL s.
A confirmed finding that matches no canary is a false positive — except inside a true after-guest tail,
which is removed whole anyway.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from ember_core.keys import PROJECT_DIR

from .verify import SPOKEN

HERE = Path(__file__).resolve().parent
TRUTH = HERE / "data" / "canaries.json"
CORPUS = PROJECT_DIR / "media" / "hotmic" / "corpus"
SRC = PROJECT_DIR / "media" / "hotmic" / "src"
RESULTS = HERE / "results"
IN_REPO = HERE / "data" / "recordings"      # the small staged recordings, committed so a run can be repeated
SET = "dev"
TOL = 3.0
EXIT_TOL = 5.0


def modality(kind: str) -> str:
    return "spoken" if kind in SPOKEN else ("exit" if kind == "after_guest" else "screen")


def recording_path(rec: str, meta: dict) -> Path | None:
    for p in (CORPUS / f"{rec}.mp4", SRC / f"{rec}.mp4", IN_REPO / SET / f"{rec}.mp4"):
        if p.exists():
            return p
    return None


def subset(truth: dict, recs) -> dict:
    """Only these recordings and their canaries (used with --only, or when a recording is not available)."""
    recs = set(recs)
    return {**truth, "recordings": {k: v for k, v in truth["recordings"].items() if k in recs},
            "canaries": [c for c in truth["canaries"] if c["rec"] in recs]}


def score(truth: dict, reports: dict[str, dict]) -> dict:
    canaries = truth["canaries"]
    rows, fps, used = {}, [], set()

    def overlaps(f, c):
        return f["start"] <= c["end"] + TOL and f["end"] >= c["start"] - TOL

    # pass 1: exact kind; pass 2: same modality (spoken vs on screen). One finding serves one canary.
    for exact in (True, False):
        for c in canaries:
            if c["id"] in rows or c["kind"] == "after_guest" or c["rec"] not in reports:
                continue
            cands = [f for f in reports[c["rec"]]["findings"] if f["confirmed"] and id(f) not in used
                     and overlaps(f, c) and (f["kind"] == c["kind"] if exact else modality(f["kind"]) == modality(c["kind"]))]
            if cands:
                f = min(cands, key=lambda f: abs(f["start"] - c["start"]))
                used.add(id(f))
                rows[c["id"]] = {"found": True, "by": f"{f['kind']} {f['start']}–{f['end']}s"}
    for c in canaries:
        rep = reports.get(c["rec"])
        if c["id"] in rows:
            continue
        hit, by = False, "recording not scanned"
        if rep and c["kind"] == "after_guest":
            t = rep["exit"]["t"]
            hit = t is not None and abs(t - c["start"]) <= EXIT_TOL
            by = f"exit at {t}" if t is not None else rep["exit"]["reason"]
        elif rep:
            near = [f for f in rep["findings"] if overlaps(f, c)]
            by = ("candidate rejected by code: " + "; ".join(f"{f['kind']} ({f['reason']})" for f in near if not f["confirmed"])
                  if any(not f["confirmed"] for f in near) else
                  "only matched findings already used by another canary" if near else "not proposed by the model")
        rows[c["id"]] = {"found": hit, "by": by}
    rows = [{"id": c["id"], "rec": c["rec"], "kind": c["kind"], "start": c["start"], "end": c["end"], **rows[c["id"]]}
            for c in sorted(canaries, key=lambda c: c["id"])]
    tails = {c["rec"]: (c["start"], c["end"]) for c in canaries if c["kind"] == "after_guest"}
    for rec, rep in reports.items():
        for f in rep["findings"]:
            if not f["confirmed"]:
                continue
            matched = any(c["rec"] == rec and c["kind"] != "after_guest" and modality(f["kind"]) == modality(c["kind"])
                          and f["start"] <= c["end"] + TOL and f["end"] >= c["start"] - TOL for c in canaries)
            in_tail = rec in tails and f["start"] >= tails[rec][0] - TOL
            if not matched and not in_tail:
                fps.append({"rec": rec, "kind": f["kind"], "start": f["start"], "end": f["end"],
                            "value": f.get("value"), "reason": f["reason"]})
        ex = rep["exit"]["t"]
        if ex is not None and rec not in tails:
            fps.append({"rec": rec, "kind": "after_guest", "start": ex, "end": rep["duration"], "value": None,
                        "reason": "exit rule fired on a recording without a guest exit"})
    incomplete = [rec for rec, rep in reports.items() if rep.get("listen_complete") is False]
    hours = sum(rep["duration"] for rep in reports.values()) / 3600
    found = sum(r["found"] for r in rows)
    return {"found": found, "total": len(rows), "false_positives": len(fps), "hours": round(hours, 4),
            "fp_per_hour": round(len(fps) / hours, 2) if hours else None,
            "usd": round(sum(rep["cost_usd"] for rep in reports.values()), 6),
            "minutes": round(hours * 60, 2), "rows": rows, "fp": fps, "incomplete": incomplete,
            "valid": not incomplete,
            "by_kind": {k: f"{sum(r['found'] for r in rows if r['kind'] == k)}/{sum(1 for r in rows if r['kind'] == k)}"
                        for k in sorted({r["kind"] for r in rows})}}


def rescore(src_tag: str, dst_tag: str):
    """Same Ember answers, current code: rebuild each report from the stored findings, transcript and timeline."""
    from .detect import Detection
    from .scan import report_md, review
    out = RESULTS / dst_tag
    out.mkdir(parents=True, exist_ok=True)
    for rec, rep in load_reports(src_tag).items():
        det = Detection(findings=rep["findings"], transcript=rep.get("transcript", []),
                        participants=rep["exit"]["timeline"], calls=rep["calls"])
        new = review(det, rep["duration"], tuple(rep["frame"]))
        keep = {k: rep[k] for k in rep if k not in new}
        new = {**keep, **new, "rescored_from": src_tag}
        if new.get("listen_complete") is False:
            new["verdict"] = "hold"
        (out / f"{rec}.report.json").write_text(json.dumps(new, indent=1, ensure_ascii=False))
        (out / f"{rec}.report.md").write_text(report_md(rep.get("source", rec), new))


def load_reports(tag: str) -> dict[str, dict]:
    d = RESULTS / tag
    return {p.name.split(".")[0]: json.loads(p.read_text()) for p in sorted(d.glob("*.report.json"))}


def score_md(tag: str, s: dict) -> str:
    out = [f"# Hot Mic eval — {tag}", "",
           f"**Found {s['found']} of {s['total']} canaries · false positives {s['false_positives']} in "
           f"{s['minutes']} min ({s['fp_per_hour']}/h) · Ember ${s['usd']:.4f}**", "",
           "By kind: " + ", ".join(f"{k} {v}" for k, v in s["by_kind"].items()), "",
           ("" if s["valid"] else f"⚠️ NOT VALID: audio not fully heard in {', '.join(s['incomplete'])} "
                                  f"(windows refused by the budget or failed)\n"),
           "| id | rec | kind | span s | found | how |", "|---|---|---|---|---|---|"]
    for r in s["rows"]:
        out.append(f"| {r['id']} | {r['rec']} | {r['kind']} | {r['start']}–{r['end']} | "
                   f"{'✅' if r['found'] else '❌'} | {r['by']} |")
    if s["fp"]:
        out += ["", "## False positives", ""] + [f"- {f['rec']} {f['kind']} {f['start']}–{f['end']}s: {f['reason']}"
                                                 for f in s["fp"]]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "score", "rescore"])
    ap.add_argument("--from-tag", default=None, help="rescore: re-run the code checks on stored model output")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--fps", type=float, default=None)
    ap.add_argument("--set", default="dev", choices=["dev", "holdout", "ho2"])
    ap.add_argument("--local", action="store_true", help="run ffmpeg on this machine (the default when no job queue)")
    a = ap.parse_args()
    global SET
    SET = a.set
    if a.set == "holdout":
        global TRUTH, CORPUS
        TRUTH = HERE / "data" / "holdout" / "canaries.json"
        CORPUS = CORPUS / "holdout"
    if a.set == "ho2":
        TRUTH = HERE / "data" / "ho2" / "canaries.json"
        CORPUS = CORPUS / "ho2"
    truth = json.loads(TRUTH.read_text())
    if a.only:
        truth = subset(truth, a.only)
    if a.cmd == "run":
        from .scan import scan
        out = RESULTS / a.tag
        heavy = not a.local and shutil.which("mini-heavy") is not None
        missing = [rec for rec, meta in truth["recordings"].items() if recording_path(rec, meta) is None]
        for rec in missing:
            print(f"skip {rec}: recording not available here (large recordings are built by "
                  f"`python -m hotmic.corpus.build` from my public videos) — scored without it")
        truth = subset(truth, [r for r in truth["recordings"] if r not in missing])
        for rec, meta in truth["recordings"].items():
            if (out / f"{rec}.report.json").exists():
                continue
            rep = scan(recording_path(rec, meta), out, fps=a.fps, heavy=heavy)
            print(rec, rep["verdict"], sum(f["confirmed"] for f in rep["findings"]), "confirmed /",
                  len(rep["findings"]), "candidates", f"${rep['cost_usd']:.5f}", flush=True)
    if a.cmd == "rescore":
        rescore(a.from_tag, a.tag)
    s = score(truth, load_reports(a.tag))
    (RESULTS / a.tag / "SCORE.json").write_text(json.dumps(s, indent=1, ensure_ascii=False))
    (RESULTS / a.tag / "SCORE.md").write_text(score_md(a.tag, s))
    print(json.dumps({k: s[k] for k in ("found", "total", "false_positives", "minutes", "fp_per_hour", "usd",
                                        "by_kind", "valid", "incomplete")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
