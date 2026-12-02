"""Count, over real evaluation runs, how often the re-check ran and how often it widened the mask.

    python -m hotmic.tools.recheck_count --tags v10-abc1234 ho1-v10-abc1234 [--write hotmic/README.md]

Reads results/<tag>/<rec>.mask.json written by `python -m hotmic.tools.maskall` (one per held recording).
N = held recordings whose clean copy was re-checked; K = those where the re-check found something and widened
the mask. Every held recording must have its mask.json, otherwise the count would be partial and the tool stops.
With --write, the text between the recheck-count markers in that file is replaced (the numbers are never typed).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .. import evaluate as E
from .maskall import row

START, END = "<!-- recheck-count:start -->", "<!-- recheck-count:end -->"


def count(tags: list[str], results: Path | None = None) -> dict:
    results = results or E.RESULTS
    runs, missing = [], []
    for tag in tags:
        d = results / tag
        reports = sorted(d.glob("*.report.json"))
        if not reports:
            raise SystemExit(f"no reports in {d}")
        for rp in reports:
            rec = rp.name[:-len(".report.json")]
            rep = json.loads(rp.read_text())
            if rep.get("verdict") != "hold":
                continue
            mp = d / f"{rec}.mask.json"
            if not mp.exists():
                missing.append(f"{tag}/{rec}")
                continue
            rep.update(json.loads(mp.read_text()))
            r = row(rec, rep)
            runs.append({"tag": tag, **r})
    if missing:
        raise SystemExit("re-check missing for: " + ", ".join(missing) + " (run maskall first)")
    ran = [r for r in runs if r["rounds"] > 0]
    return {"tags": tags, "n": len(ran), "k": sum(r["widened"] for r in ran),
            "clean": sum(r["clean"] for r in ran), "runs": runs}


def sentence(c: dict) -> str:
    tags = " and ".join(f"`{t}`" for t in c["tags"])
    return (f"On real runs the re-check widened the mask in {c['k']} of {c['n']} held recordings "
            f"({tags}; {c['clean']} of {c['n']} clean after the re-check; counted by "
            f"`python -m hotmic.tools.recheck_count` from `results/<tag>/<rec>.mask.json`).")


def write(path: Path, text: str) -> None:
    src = path.read_text()
    pat = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if not pat.search(src):
        raise SystemExit(f"markers {START} … {END} not found in {path}")
    path.write_text(pat.sub(lambda _: f"{START}\n{text}\n{END}", src, count=1))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", nargs="+", required=True)
    ap.add_argument("--write", type=Path, help="replace the text between the recheck-count markers in this file")
    a = ap.parse_args(argv)
    c = count(a.tags)
    for r in c["runs"]:
        print(f"{r['tag']}/{r['rec']}: rounds {r['rounds']} · widened {'yes' if r['widened'] else 'no'} · "
              f"clean {'yes' if r['clean'] else 'NO'}")
    s = sentence(c)
    print(s)
    if a.write:
        write(a.write, s)
    return c


if __name__ == "__main__":
    main()
