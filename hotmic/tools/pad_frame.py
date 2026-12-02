"""One frame, three videos side by side: original | base mask | this mask (one ffmpeg job on the queue).

    python -m hotmic.tools.pad_frame --t 24.3 --out OUT.jpg --lane NAME ORIGINAL BASE_CLEAN PAD_CLEAN
"""
from __future__ import annotations

import argparse

from ember_core import media


def frame_cmd(srcs: list[str], dst: str, t: float, width: int = 960) -> list[str]:
    argv = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for s in srcs:
        argv += ["-ss", f"{t:.3f}", "-i", s]
    n = len(srcs)
    fc = "".join(f"[{k}:v]scale={width}:-2,setsar=1[s{k}];" for k in range(n)) + \
         "".join(f"[s{k}]" for k in range(n)) + f"hstack=inputs={n}[v]"
    return argv + ["-filter_complex", fc, "-map", "[v]", "-frames:v", "1", "-q:v", "2", dst]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--t", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--lane", required=True)
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("srcs", nargs="+")
    a = ap.parse_args(argv)
    media.run(frame_cmd(a.srcs, a.out, a.t, a.width), lane=a.lane, timeout="10m", heavy=True)
    print(a.out)


if __name__ == "__main__":
    main()
