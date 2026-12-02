#!/usr/bin/env python3
"""Re-count Muse Ember spend from the call log, independently of the logged $ values.

    python3 scripts/recount.py [LOG_DIR ...] [--usage-usd 0.42] [--json]

LOG_DIR defaults to ../spend next to the repo (or ./trace in a published repo). For
every line it recomputes $ from the raw `usage` object with the published prices
(ember_core/pricing.py), then compares:
  * per line: recomputed vs logged `usd` (lines with billed=yes);
  * total: confirmed spend (billed=yes) and the upper bound (+ calls whose billing is
    unknown, e.g. a timeout — logged at their worst-case estimate);
  * optional: the total from the Meta Usage page (--usage-usd).
Exit code 0 when every confirmed line matches to the nano-dollar, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from ember_core.pricing import cost_usage, normalize_usage  # noqa: E402

CENT = Decimal("0.01")


def default_dirs() -> list[Path]:
    for d in (REPO.parent / "spend", REPO / "trace"):
        if d.is_dir():
            return [d]
    return []


def recount(dirs: list[Path]) -> dict:
    lanes = defaultdict(lambda: {"calls": 0, "confirmed": Decimal(0), "logged": Decimal(0), "unknown": Decimal(0),
                                 "input": 0, "cached": 0, "output": 0, "reasoning": 0})
    mismatches, files, bad_lines = [], [], 0
    for d in dirs:
        for f in sorted(Path(d).glob("*.jsonl")):
            files.append(str(f))
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    bad_lines += 1
                    continue
                lane = lanes[r.get("lane") or f.stem]
                logged = Decimal(str(r.get("usd") or 0))
                lane["logged"] += logged
                billed = r.get("billed", "yes" if r.get("usage") else "no")
                if billed == "yes":
                    lane["calls"] += 1
                    re_usd = cost_usage(r.get("usage"))
                    lane["confirmed"] += re_usd
                    n = normalize_usage(r.get("usage"))
                    for k in ("input", "cached", "output", "reasoning"):
                        lane[k] += n[k]
                    if re_usd != logged:
                        mismatches.append({"file": f.name, "line": i, "logged": str(logged), "recount": str(re_usd)})
                elif billed == "unknown":
                    lane["unknown"] += logged
    total_conf = sum((v["confirmed"] for v in lanes.values()), Decimal(0))
    total_logged = sum((v["logged"] for v in lanes.values()), Decimal(0))
    total_unknown = sum((v["unknown"] for v in lanes.values()), Decimal(0))
    tokens = {k: sum(v[k] for v in lanes.values()) for k in ("calls", "input", "cached", "output", "reasoning")}
    return {"files": files, "lanes": lanes, "tokens": tokens, "confirmed": total_conf, "logged": total_logged,
            "unknown_upper": total_unknown, "upper_bound": total_conf + total_unknown,
            "mismatches": mismatches, "bad_lines": bad_lines}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("dirs", nargs="*", type=Path)
    ap.add_argument("--usage-usd", type=Decimal, help="total from the Meta Usage page, to compare (to the cent)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    dirs = a.dirs or default_dirs()
    if not dirs:
        print("no log directory found (pass one)", file=sys.stderr)
        return 2
    r = recount(dirs)
    ok = not r["mismatches"] and r["bad_lines"] == 0
    usage_ok = None
    if a.usage_usd is not None:
        usage_ok = r["confirmed"].quantize(CENT) == a.usage_usd.quantize(CENT)
        ok = ok and usage_ok
    if a.json:
        out = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items() if k != "lanes"}
        out["lanes"] = {k: {kk: (str(vv) if isinstance(vv, Decimal) else vv) for kk, vv in v.items()}
                        for k, v in r["lanes"].items()}
        out["ok"], out["usage_match"] = ok, usage_ok
        print(json.dumps(out, indent=2))
    else:
        print(f"files: {len(r['files'])}  ({', '.join(Path(f).name for f in r['files'])})")
        print(f"{'lane':<14}{'calls':>7}{'input':>11}{'cached':>9}{'output':>10}{'reasoning':>11}{'confirmed $':>15}")
        for name, v in sorted(r["lanes"].items()):
            print(f"{name:<14}{v['calls']:>7}{v['input']:>11}{v['cached']:>9}{v['output']:>10}{v['reasoning']:>11}"
                  f"{v['confirmed']:>15.9f}")
        print(f"confirmed spend (recounted from usage): ${r['confirmed']:.9f}  ≈ ${r['confirmed'].quantize(CENT)}")
        print(f"sum of logged usd:                      ${r['logged']:.9f}")
        print(f"unknown-billing calls (worst case):     ${r['unknown_upper']:.9f}  → upper bound ${r['upper_bound']:.9f}")
        t = r["tokens"]
        print(f"tokens, all lanes (compare with the Usage page): input {t['input']:,} · output {t['output']:,} · "
              f"cached {t['cached']:,} ({100 * t['cached'] / max(t['input'], 1):.1f} % of input) · "
              f"billed calls {t['calls']:,}")
        print(f"per-line mismatches: {len(r['mismatches'])}  unparsable lines: {r['bad_lines']}")
        for m in r["mismatches"][:10]:
            print("  mismatch", m)
        if usage_ok is not None:
            print(f"Usage page ${a.usage_usd} vs recount ${r['confirmed'].quantize(CENT)}: "
                  f"{'MATCH' if usage_ok else 'DIFFERENT'}")
        print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
