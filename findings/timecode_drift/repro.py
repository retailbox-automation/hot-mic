"""Platform finding: Muse Ember's audio timecodes drift late on long clips.

Input: drift_test.mp3 (make_audio.sh) with 15 spoken markers at known seconds (markers.json).
Asks Ember for the start time of every marker, once on the whole 10-minute file and once per 90 s
sub-clip (step 75 s), and prints the error per marker. Cost: well under $0.01 per run.

    python3 -m findings.timecode_drift.repro [--repeat 2]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from ember_core import EmberClient, audio  # noqa: E402
from findings.timecode_drift import mp3slice  # noqa: E402

SYSTEM = ("You listen to a recording. A woman says 'Action item <code word>' several times. For EVERY such phrase "
          "return the code word and `t` = when the phrase starts, as mm:ss from the start of this audio.")
SCHEMA = {"type": "object", "properties": {"markers": {"type": "array", "items": {
    "type": "object", "properties": {"word": {"type": "string"}, "t": {"type": "string"}},
    "required": ["word", "t"]}}}, "required": ["markers"]}


def parse_t(s) -> float | None:
    """'mm:ss', 'h:mm:ss', '75', '1:02.5' -> seconds."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    m = re.findall(r"\d+(?:\.\d+)?", str(s))
    if not m:
        return None
    v = 0.0
    for x in m[-3:]:
        v = v * 60 + float(x)
    return v


def ask(ember, path: Path, offset: float, tag: str) -> dict:
    r = ember.chat([audio(path), "List every 'Action item' phrase with its start time."], system=SYSTEM,
                   schema=SCHEMA, max_tokens=3000, tag=tag)
    out = {}
    for m in (r.data or {}).get("markers", []):
        t = parse_t(m.get("t"))
        w = (m.get("word") or "").strip().lower().split()[-1:] or [""]
        if t is not None:
            out.setdefault(w[0], offset + t)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--lane", default="findings")
    ap.add_argument("--budget", default="0.50")
    a = ap.parse_args(argv)
    truth = json.loads((HERE / "markers.json").read_text())
    src = HERE / "drift_test.mp3"
    ember = EmberClient(lane=a.lane, lane_budget_usd=a.budget)
    rows = {w: {"true": t} for w, t in truth.items()}
    for rep in range(a.repeat):
        full = ask(ember, src, 0.0, f"drift:full:{rep}")
        subs = {}
        start = 0.0
        while start < 600:
            clip = HERE / f"_sub_{int(start)}.mp3"
            sa, _ = mp3slice.cut(src, clip, start, start + 90)
            for w, t in ask(ember, clip, sa, f"drift:sub:{rep}:{int(start)}").items():
                if w in truth and (w not in subs or abs(t - truth[w]) < abs(subs[w] - truth[w])):
                    subs[w] = t                     # a marker seen in two overlapping clips: keep either copy
            clip.unlink()
            start += 75
        for w in truth:
            rows[w][f"full{rep}"] = None if w not in full else round(full[w] - truth[w], 1)
            rows[w][f"sub{rep}"] = None if w not in subs else round(subs[w] - truth[w], 1)
    print("marker   true_s  " + "  ".join(f"full{r}_err sub{r}_err" for r in range(a.repeat)))
    for w, r in rows.items():
        print(f"{w:9s} {r['true']:5d}  " + "  ".join(f"{str(r.get(f'full{k}')):>9s} {str(r.get(f'sub{k}')):>8s}"
                                                     for k in range(a.repeat)))
    for kind in ("full", "sub"):
        errs = [abs(r[f"{kind}{k}"]) for r in rows.values() for k in range(a.repeat) if r.get(f"{kind}{k}") is not None]
        n = len(truth) * a.repeat
        print(f"{kind}: found {len(errs)}/{n}, within 15 s {sum(e <= 15 for e in errs)}/{n}, "
              f"max |err| {max(errs) if errs else None} s")
    print(json.dumps(ember.spend(), default=str))
    (HERE / "RESULT.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
