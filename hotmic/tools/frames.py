"""Grab one frame at each given second into a single grid image — on the mini (ffmpeg), copied back.

    python -m hotmic.tools.frames <video.mp4> <out.jpg> 64 101 127 [--cols 2] [--width 960]
"""
from __future__ import annotations

import argparse
import math

from ember_core import media

LANE = "CT2911-EMBER-HOTMIC"


def grid_cmd(src: str, dst: str, times: list[float], cols: int = 2, width: int = 960) -> list[str]:
    rows = math.ceil(len(times) / cols)
    ts = list(times) + [times[-1]] * (cols * rows - len(times))      # pad the grid with the last time
    n = len(ts)
    parts = [f"[0:v]split={n}" + "".join(f"[s{k}]" for k in range(n))]
    for k, t in enumerate(ts):
        parts.append(f"[s{k}]trim=start={t:.2f}:duration=0.6,setpts=PTS-STARTPTS,select='eq(n\\,0)',"
                     f"scale={width}:-2,setsar=1[f{k}]")
    layout = "|".join(("0" if i % cols == 0 else "+".join(["w0"] * (i % cols))) + "_" +
                      ("0" if i // cols == 0 else "+".join(["h0"] * (i // cols))) for i in range(n))
    fc = ";".join(parts) + ";" + "".join(f"[f{k}]" for k in range(n)) + f"xstack=inputs={n}:layout={layout}[v]"
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-filter_complex", fc, "-map", "[v]",
            "-frames:v", "1", "-q:v", "3", dst]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("times", nargs="+", type=float)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--width", type=int, default=960)
    a = ap.parse_args()
    media.run(grid_cmd(a.src, a.dst, a.times, a.cols, a.width), lane=LANE, timeout="10m")
    print(a.dst)


if __name__ == "__main__":
    main()
