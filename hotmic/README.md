# hotmic — module reference

What Hot Mic is, the measured numbers, the proof files and the known limits are in the **README at the root of
the repository**; this page only maps the code.

## Commands

```bash
python -m hotmic serve --demo                          # replay of a recorded run: no key, no model calls → http://127.0.0.1:8765/
python -m hotmic export --demo site/                   # the same screen as a static folder (open site/index.html)
export META_MODEL_API_KEY=...                          # then, with ffmpeg installed:
python -m hotmic check meeting.mp4 --out run/          # findings → clean copy → re-check → report.json, report.html
python -m hotmic serve run/                            # the screen for that result; Send writes to run/outbox/
python -m hotmic.evaluate run --tag v10 && python -m hotmic.evaluate run --set holdout --tag ho1-v10
python -m hotmic.tools.maskall --tag v10               # mask + re-check every held recording of a run
python -m hotmic.tools.recheck_count --tags v10 ho1-v10 --write hotmic/README.md   # the count below, from the results
pytest                                                 # offline tests
```

## Files

| Path | What it does |
|---|---|
| `detect.py` | Ember watches video chunks (picture + sound): participants, on-screen findings with time and box |
| `listen.py` | Ember listens to the audio track in short windows; time of speech = window offset |
| `verify.py` | code decides: Luhn + card network, key formats, password word + value, the last-external-participant exit rule |
| `scene.py` | picture jump inside a blur box (ffmpeg samples, mean absolute difference): where the screen of an on-screen secret began |
| `mask.py` | one ffmpeg command: mute, blur, cut the tail; a blur grows 60 % of the text height up and down, a card blur covers the whole payment form, and text boxes also cover the line below: the model often boxes the label, not the value |
| `scan.py` | the whole pass on one recording, and the re-check loop on the clean copy (`mask_and_check`) |
| `chunker.py` | cuts a long recording into overlapping chunks in one ffmpeg job |
| `app/` | the screen (`page.py`), real before/after frames (`frames.py`), `check` (`check.py`), local server and static export (`server.py`) |
| `evaluate.py` | scores a run against `data/canaries.json` (dev) or `data/holdout/canaries.json` (held-out) |
| `corpus/` | builds the synthetic corpus (macOS `say` + Pillow + ffmpeg) |
| `tools/` | `maskall` (mask + re-check a whole run), `recheck_count` (how often the re-check widened the mask), `proof` (before/after frames and muted-span levels), `frames`, `sheets`, `scene_calib` (picture-jump threshold), `pad_check` (OCR of the clean copy against the original), `pad_frame` (original / base mask / this mask on one frame) |
| `probe/` | platform probe: what one minute of mp4 really costs in tokens (`video_cost.py`) |
| `data/` | ground truth: synthetic canaries and hard negatives (`CANARIES.md`) |
| `results/`, `proof/` | evaluation runs and proof files referenced from the root README |

## Blur start inside its own scene

The blur of an on-screen secret starts `SCREEN_PAD` = 1.0 s before the model's time `a`, because the key can be visible earlier
than the model says. If the screen changed inside that margin, the part before the change is another scene (numbers people
need), so the start is `max(a - SCREEN_PAD, t_scene)`. `t_scene` is the last picture jump in the blur rectangle (not the whole
frame: participant tiles move) inside `[a - SCREEN_PAD, a]`; no jump, same start as before. Where the model's time is a little
early (the model names the moment about 0.3 s before the screen changes on mtgD, and 0.0-0.2 s on mtgC, both held-out), a jump in `(a, a + SCENE_AHEAD]`, `SCENE_AHEAD` = 0.5 s,
moves the start to `a`: the blur is always on at the model's time, never later. The end of the blur and the mute are not touched.

- Interface: `mask.plan(..., scene_cut=f, src=path)` with `f(src, t0, t1, (x, y, w, h)) -> float | None`; tests pass a stand-in.
  `scan.mask_and_check(..., scene_cut=)` passes it on; `tools.maskall` uses `scene.FfmpegSceneCut` (one ffmpeg job per box on the queue; `--no-scene-cut` = the old rule).
- Detector: 10 samples a second of the box (scaled to at most 160 px wide, gray); the mean absolute difference of neighbouring samples
  above `SCENE_JUMP` = **40** is a jump; the time returned is the last sample before it (the blur may start one sample early, never late).
  A failed job gives no jump (the old, wider blur).
- Threshold: measured on 12 on-screen findings of 5 recordings (pbp, nc1, oah; mtgC, mtgD of ho1), window `a - 8 s ... a + 2 s`, 1190 pairs of
  neighbouring samples (`results/scene-calib-2026-12-02.json`, `python -m hotmic.tools.scene_calib`). Noise is under 1 almost everywhere; the screen replaced by
  a card form, a key, a password: 68.5, 84.0, 87.1, 160.3, 160-210 (eight pairs). The largest other pair is 32.2 (a terminal line printed inside the box),
  nine more between 12 and 30, 1172 pairs under 12. 40 sits between 32.2 and 68.5; a lower value would treat typing inside the margin as a new
  scene and leave the line typed before it unblurred. Smaller scene changes in a large box (8.0, 7.6, 11.1 and 3.2 pairs at a key line) are not caught: the old, wider blur stays.
- Not measured: the pairs were taken at 10 a second on synthetic recordings (staged meetings, rendered screens); a real screen share with a scrolling window
  or video inside the box can pass the threshold anywhere.

## Re-check on real runs

<!-- recheck-count:start -->
On real runs the re-check widened the mask in 3 of 8 held recordings (`v10-38cbe33` and `ho1-v10-38cbe33`; 8 of 8 clean after the re-check; counted by `python -m hotmic.tools.recheck_count` from `results/<tag>/<rec>.mask.json`).
<!-- recheck-count:end -->

Every Ember call goes through `ember_core` (spend ledger, hard stop, trace).
