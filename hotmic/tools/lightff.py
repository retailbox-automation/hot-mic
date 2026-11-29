"""Light local ffmpeg on the Studio under the coordinator's limits (CT2811-EMBER, 2026-11-29):
nice 19, -threads 1, one process at a time, load1 <= 20, total ffmpeg CPU <= 900 s until 13:20Z.
Every run is logged with its CPU seconds to media/hotmic/work/ffmpeg-cpu.jsonl."""
from __future__ import annotations

import fcntl
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
LOG = PROJECT / "media" / "hotmic" / "work" / "ffmpeg-cpu.jsonl"
CPU_BUDGET_S = 900.0
MAX_LOAD = 20.0


def spent() -> float:
    if not LOG.exists():
        return 0.0
    return sum(json.loads(l)["cpu_s"] for l in LOG.read_text().splitlines() if l.strip())


def run(args: list[str], *, note: str = "") -> float:
    """args = ffmpeg arguments after 'ffmpeg'. Returns CPU seconds used."""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG.with_suffix(".lock"), "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)  # one ffmpeg at a time
        if spent() >= CPU_BUDGET_S:
            raise SystemExit(f"ffmpeg CPU budget used: {spent():.0f}s >= {CPU_BUDGET_S:.0f}s")
        while os.getloadavg()[0] > MAX_LOAD:
            print(f"load1 {os.getloadavg()[0]:.1f} > {MAX_LOAD}, waiting", file=sys.stderr)
            time.sleep(30)
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        argv = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-threads", "1", *args]
        t0 = time.time()
        p = subprocess.run(argv, cwd=PROJECT, capture_output=True, text=True)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "cpu_s": round(cpu, 2),
               "wall_s": round(time.time() - t0, 2), "load1": round(os.getloadavg()[0], 1), "rc": p.returncode,
               "note": note, "args": args[-1]}
        with open(LOG, "a") as f:
            f.write(json.dumps(rec) + "\n")
        if p.returncode != 0:
            raise RuntimeError(f"ffmpeg rc={p.returncode}: {p.stderr[-500:]}")
        return cpu


if __name__ == "__main__":
    if sys.argv[1:] == ["--spent"]:
        print(f"{spent():.1f}s of {CPU_BUDGET_S:.0f}s")
    else:
        print(f"{run(sys.argv[1:]):.2f}s cpu; total {spent():.1f}s")
