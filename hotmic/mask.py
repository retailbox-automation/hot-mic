"""Turn confirmed findings into one ffmpeg command: mute spoken secrets, blur on-screen secrets,
and cut everything after the last external participant left. The command runs locally or on a job queue (ember_core.media)."""
from __future__ import annotations

import math

from dataclasses import dataclass, field
from typing import Callable, Optional, Tuple

# scene_cut(src, t0, t1, (x, y, w, h)) -> time of the last picture jump inside the box between t0 and t1, or None
SceneCut = Callable[[str, float, float, Tuple[int, int, int, int]], Optional[float]]

SPOKEN_PAD_BEFORE = 3.0  # speech times come from ~10-s audio windows: the value can start before the finding
SPOKEN_PAD_AFTER = 1.0   # (pbp 2026-11-29: with 0.6 s the first digits "739" of a PIN stayed audible)
SCENE_AHEAD = 0.5      # a picture jump up to this many seconds AFTER the model's time also counts: held-out recordings
                       # show the model's time 0.1-0.35 s before the screen with the key appears (mtgD, mtgC, 2026-12-02);
                       # the blur then starts at the model's time, never later (a blur is always on at a)
SCREEN_PAD = 1.0       # seconds of blur around an on-screen secret; it never starts before the last picture jump in
                       # the box inside the margin (scene_cut): the screen before the jump shows other things people need
BOX_GROW = 0.15        # enlarge the model's box by 15 % of its width on the left and right (boxes are approximate)
BOX_GROW_Y = 0.6       # ...by 60 % of its height below: the box often sits half a line too high, and a blur that
                       # stops mid-line leaves half of every character readable (demo mtgC, 2026-12-02)...
BOX_UP = 0.15          # ...and by only 15 % of its height above: measured on all 24 on-screen findings of the 8 held
                       # recordings and the demo (hotmic/results/box-offsets.md), the most the box top sat below the
                       # value's top was 3.8 px on a 54 px box (pbp); (3.8 + 4) / 54 = 0.144. With 60 % above, the
                       # line over a password ("user: noreply") was half blurred.
CARD_BELOW = 3.0       # a card number box also covers 3x its height below: expiry, CVC and name fields sit there...
CARD_BELOW_MIN = 160   # ...but at least 16 % of the frame height (0-1000 units): with a tight box on the number
                       # row, 3x its height stopped above the expiry/CVC/name row (mtgA 2026-12-02)
ONE_LINE_MAX = 0.045   # a box at most 4.5 % of the frame height is one text line (measured: one-line boxes 3-4 %,
                       # boxes over several lines 5 % and more, hotmic/results/box-offsets.md)
LINE_H = 35            # one text line in 0-1000 units (3.5 % of the frame height): the down margin of a box over
                       # several lines (a key) is counted from one line, not from the whole box (pbp: "TOTAL 75 checks" line)
TEXT_BELOW = 1.5       # a one-line key or password box also covers 1.5x its height below: the value often wraps onto the
                       # next line, and the model can box the label line instead (mtgA 2026-12-02:
                       # "aws_secret_access_key =" boxed, the key itself on the line under it)
AWAY_PAD_START = 0.75  # a guest away (left → rejoined): the mute starts 0.75 s after the "left" time and ends 0.75 s
AWAY_PAD_END = 0.75    # after the "joined" time. The model's participant times run early (demo mtgC 2026-12-02, timed
                       # against the audio of the original: "left" 19.0 vs the guest's last word 19.38 and the host's
                       # first word 20.16; "joined" 25.0 vs the host's last word 25.30 and the guest's "I'm back" 26.08),
                       # so [19.75, 25.75] keeps 0.37 / 0.41 s of silence on the left and 0.45 / 0.33 s on the right.
KEY_RIGHT = 1.0        # a key box also covers 1x its width to the right: keys are long lines and the model's box
                       # can stop mid-line (pbp 2026-11-29: the tail "…xRfiCYEXAMPLEKEY" stayed readable)


@dataclass
class MaskPlan:
    mute: list[tuple[float, float]] = field(default_factory=list)
    blur: list[dict] = field(default_factory=list)       # {"start","end","x","y","w","h","why"}
    cut_at: float | None = None
    away: list[tuple[float, float]] = field(default_factory=list)   # mutes for a guest who was away and came back
    actions: list[str] = field(default_factory=list)


def _merge(iv: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def one_line(box) -> bool:
    """The model's box is one text line tall. A box over several lines already holds the line under the first one;
    growing it by 1.5x its height again hid unrelated lines below (pbp 2026-12-02: "TOTAL 75 checks: 75 PASS")."""
    if not box or len(box) != 4:
        return False
    y0, y1 = float(box[1]), float(box[3])
    if max(box) <= 1.0:
        y0, y1 = y0 * 1000, y1 * 1000
    return (y1 - y0) / 1000 <= ONE_LINE_MAX


def box_px(box, frame_w: int, frame_h: int, below: float = 0.0, right: float = 0.0,
           grow: float = 0.0, below_min: float = 0.0, down_line: bool = False) -> tuple[int, int, int, int] | None:
    """0-1000 box → even pixel rect (x, y, w, h), grown by BOX_GROW sideways and BOX_UP up and BOX_GROW_Y down (plus
    `grow` both ways, and `below` x its height downwards, at least `below_min` units), clamped; None if unusable.
    `down_line`: BOX_GROW_Y is counted from one line (LINE_H), not from the box height (a box over several lines)."""
    if not box or len(box) != 4:
        return None
    x0, y0, x1, y1 = (float(v) for v in box)
    if max(x0, y0, x1, y1) <= 1.0:          # model answered in 0-1 fractions
        x0, y0, x1, y1 = (v * 1000 for v in (x0, y0, x1, y1))
    if x1 <= x0 or y1 <= y0:
        return None
    gw, up, down = (x1 - x0) * (BOX_GROW + grow), (y1 - y0) * (BOX_UP + grow), (min(y1 - y0, LINE_H) if down_line else y1 - y0) * BOX_GROW_Y + (y1 - y0) * grow
    extra, ext_r = max((y1 - y0) * below, below_min if below else 0.0), (x1 - x0) * right
    x0, y0, x1, y1 = max(0, x0 - gw), max(0, y0 - up), min(1000, x1 + gw + ext_r), min(1000, y1 + down + extra)
    x = int(x0 / 1000 * frame_w) // 2 * 2
    y = -(-math.ceil(y0 / 1000 * frame_h) // 2) * 2        # top rounded DOWN the frame: never into the line above
    yb = -(-math.ceil(y1 / 1000 * frame_h) // 2) * 2       # bottom rounded down the frame too: never short of the value
    w, h = int((x1 - x0) / 1000 * frame_w) // 2 * 2, yb - y
    if w < 16 or h < 8:
        return None
    return x, y, min(w, frame_w - x), min(h, frame_h - y)


def plan(confirmed: list[dict], exit_t: float | None, duration: float, frame_w: int, frame_h: int,
         widen: dict[int, float] | None = None, grow_box: dict[int, float] | None = None,
         away: list | None = None, scene_cut: SceneCut | None = None, src: str | None = None) -> MaskPlan:
    """away: [(left_t, joined_t, ...)] from verify.away_windows — hosts talking while the guest was out of the call.
    widen: {index: extra seconds} from the re-listen check; grow_box: {index: extra box growth} from the
    re-look check (a secret still readable on a frame of the clean copy).
    scene_cut + src: the blur of an on-screen secret starts at max(a - SCREEN_PAD, last picture jump in its box
    inside [a - SCREEN_PAD, a]); without them, or with no jump, at a - SCREEN_PAD. The end and the mute are not touched."""
    grow_box = grow_box or {}
    mp = MaskPlan()
    widen = widen or {}
    for i, f in enumerate(confirmed):
        a, b = float(f["start"]), float(f["end"])
        if f["kind"].startswith("spoken"):
            extra = widen.get(i, 0.0)
            mp.mute.append((max(0.0, a - SPOKEN_PAD_BEFORE - extra), min(duration, b + SPOKEN_PAD_AFTER + extra)))
            mp.actions.append(f"mute {a:.1f}–{b:.1f}s ({f['kind']})")
        else:
            card = f["kind"] == "card_on_screen"
            r = box_px(f.get("box"), frame_w, frame_h,
                       below=CARD_BELOW if card else TEXT_BELOW if one_line(f.get("box")) else 0.0,
                       right=0.0 if card else KEY_RIGHT, grow=grow_box.get(i, 0.0),
                       below_min=CARD_BELOW_MIN if card else 0.0,
                       down_line=f["kind"] == "key_on_screen" and not one_line(f.get("box")))
            full = r is None
            x, y, w, h = r if r else (0, 0, frame_w // 2 * 2, frame_h // 2 * 2)
            start = max(0.0, a - SCREEN_PAD)
            cut = None
            if scene_cut is not None and src is not None and not full:
                rect = (x, y, w, h)
                t = scene_cut(src, start, a, rect)                    # the last jump in the margin: the key's screen began there
                if t is not None and start <= float(t) <= a:          # a jump outside the margin does not count
                    cut = start = float(t)
                elif t is None and scene_cut(src, a, min(duration, a + SCENE_AHEAD), rect) is not None:
                    cut = start = a                                    # the model's time was a little early (the screen changes
                                                                       # just after it): the blur is on at the model's time, no earlier
            mp.blur.append({"start": start, "end": min(duration, b + SCREEN_PAD),
                            "x": x, "y": y, "w": w, "h": h, "why": f["kind"], "finding": i, "scene_cut": cut})
            mp.actions.append(f"blur {'whole frame' if full else f'{w}x{h} at {x},{y}'} {a:.1f}–{b:.1f}s ({f['kind']})"
                              + (f", starts at the picture change {cut:.2f}s" if cut is not None else ""))
    for w in away or []:
        a, b = round(float(w[0]) + AWAY_PAD_START, 2), round(min(duration, float(w[1]) + AWAY_PAD_END), 2)
        if b > a:
            mp.away.append((a, b))
            mp.mute.append((a, b))
            mp.actions.append(f"mute {a:.1f}–{b:.1f}s (talk while the guest was away)")
    mp.mute = _merge(mp.mute)
    if exit_t is not None and exit_t < duration - 1.0:
        mp.cut_at = round(exit_t, 2)
        mp.actions.append(f"cut everything after {exit_t:.1f}s (last external participant left)")
    return mp


def ffmpeg_cmd(src: str, dst: str, mp: MaskPlan) -> list[str]:
    argv = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src]
    vf, last = [], "0:v"
    for k, b in enumerate(mp.blur):
        r = max(2, min(30, min(b["w"], b["h"]) // 2 - 2))
        cr = max(1, min(r, min(b["w"], b["h"]) // 4 - 2))
        en = f"between(t,{b['start']:.2f},{b['end']:.2f})"
        vf.append(f"[{last}]split[m{k}][c{k}];[c{k}]crop={b['w']}:{b['h']}:{b['x']}:{b['y']},boxblur={r}:3:{cr}:3[b{k}];"
                  f"[m{k}][b{k}]overlay={b['x']}:{b['y']}:enable='{en}'[v{k}]")
        last = f"v{k}"
    if mp.mute:
        expr = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in mp.mute)
        vf.append(f"[0:a]volume=enable='{expr}':volume=0[a]")
    if vf:
        argv += ["-filter_complex", ";".join(vf)]
    argv += ["-map", f"[{last}]" if mp.blur else "0:v", "-map", "[a]" if mp.mute else "0:a?"]
    if mp.cut_at is not None:
        argv += ["-t", f"{mp.cut_at:.2f}"]
    argv += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-c:a", "aac",
             "-b:a", "96k", "-movflags", "+faststart", dst]
    return argv
