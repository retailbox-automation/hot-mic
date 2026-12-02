"""The blur of an on-screen secret starts at the last picture jump inside the margin, never earlier than a - SCREEN_PAD.
No ffmpeg, no network: the detector is a stand-in function, or the real one fed with synthetic samples."""
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ember_core import media
from hotmic import mask as M
from hotmic import scene as SC

PLANTED = "AKIAPLANTEDVALUE12345"          # the secret's value in the fixture: it must never appear in any output
A, B = 25.0, 29.0


def finding(**kw):
    f = {"kind": "key_on_screen", "start": A, "end": B, "box": [180, 350, 540, 380], "value": PLANTED}
    f.update(kw)
    return f


def make_plan(detector, **kw):
    return M.plan([finding(**kw)], None, 52.0, 1280, 720, scene_cut=detector, src="rec.mp4")


def test_no_jump_the_margin_stays_whole():
    seen = []
    mp = make_plan(lambda *a: seen.append(a))           # returns None: same scene all along
    assert mp.blur[0]["start"] == A - M.SCREEN_PAD and mp.blur[0]["end"] == B + M.SCREEN_PAD
    assert mp.blur[0]["scene_cut"] is None
    # the detector is asked about the margin only, in the blur rectangle (pixels), not the whole frame
    (src, t0, t1, box), = seen
    b = mp.blur[0]
    assert (src, t0, t1) == ("rec.mp4", A - M.SCREEN_PAD, A) and box == (b["x"], b["y"], b["w"], b["h"])
    assert box[2] < 1280 and box[3] < 720


def test_jump_inside_the_margin_moves_the_start_to_it_and_the_key_stays_covered():
    t_scene = A - 0.4
    mp = make_plan(lambda *a: t_scene)
    b = mp.blur[0]
    assert b["start"] == t_scene and b["scene_cut"] == t_scene
    assert b["start"] > A - M.SCREEN_PAD                                  # the screen before the jump is not blurred
    for t_key in (A - 0.4, A, (A + B) / 2, B):                          # the key is visible from the jump on: every such moment is covered
        assert b["start"] <= t_key <= b["end"]
    assert b["end"] == B + M.SCREEN_PAD                                  # the end is not touched
    assert "picture change" in mp.actions[0]


def test_jump_outside_the_margin_changes_nothing():
    for t in (A - M.SCREEN_PAD - 2.0, A - M.SCREEN_PAD - 0.01, A + 0.5):   # before the margin; after the model's time
        mp = make_plan(lambda *a, t=t: t)
        assert mp.blur[0]["start"] == A - M.SCREEN_PAD and mp.blur[0]["scene_cut"] is None


def test_without_a_detector_the_plan_is_what_it_was():
    plain = M.plan([finding()], None, 52.0, 1280, 720)
    assert plain.blur[0]["start"] == A - M.SCREEN_PAD
    assert plain.blur[0]["end"] == B + M.SCREEN_PAD


def test_the_mute_and_the_end_do_not_move():
    spoken = {"kind": "spoken_card", "start": 19.0, "end": 25.0, "box": None, "value": "4111"}
    base = M.plan([spoken, finding()], 45.0, 52.0, 1280, 720)
    moved = M.plan([spoken, finding()], 45.0, 52.0, 1280, 720, scene_cut=lambda *a: A - 0.3, src="rec.mp4")
    assert moved.mute == base.mute and moved.cut_at == base.cut_at
    assert moved.blur[0]["end"] == base.blur[0]["end"]


def test_the_planted_value_is_in_no_output():
    mp = make_plan(lambda *a: A - 0.4)
    out = json.dumps(asdict(mp), ensure_ascii=False) + " ".join(mp.actions) + repr(mp)
    out += " ".join(M.ffmpeg_cmd("in.mp4", "out.mp4", mp))
    assert PLANTED not in out and PLANTED[:6] not in out
    assert "start" in out                                                # the output is not empty: the check can fail


def test_the_key_after_the_jump_stays_closed_with_the_real_detector():
    # synthetic samples of the box: the invoices screen (gray 60) until 24.3, the key screen (gray 200) from 24.4
    fps, t0 = SC.SCENE_FPS, A - M.SCREEN_PAD
    n = int(M.SCREEN_PAD * fps) + 1
    samples = [np.full((8, 40), 60 if t0 + k / fps < 24.35 else 200, dtype=np.uint8) for k in range(n)]
    t_scene = SC.last_jump(samples, t0)
    assert t_scene is not None and abs(t_scene - 24.3) < 1e-9             # the last sample of the old screen
    mp = make_plan(lambda src, a, b, box: SC.last_jump(samples, a))
    assert mp.blur[0]["start"] == t_scene and mp.blur[0]["start"] <= 24.4 <= mp.blur[0]["end"]


# ---- the detector itself -----------------------------------------------------------------------------------
def flat(v, n=3):
    return [np.full((6, 6), v, dtype=np.uint8) for _ in range(n)]


def test_last_jump_takes_the_last_one_and_ignores_small_noise():
    noise = [np.full((6, 6), 100 + (k % 2), dtype=np.uint8) for k in range(6)]
    assert SC.last_jump(noise, 10.0) is None
    two = flat(50) + flat(200) + flat(50)                                 # jumps between samples 2|3 and 5|6
    assert SC.last_jump(two, 10.0, fps=10.0) == 10.0 + 5 / 10.0
    assert SC.last_jump(flat(50), 10.0) is None and SC.last_jump([], 10.0) is None


def test_last_jump_threshold_is_the_mean_difference():
    a = np.zeros((10, 10), dtype=np.uint8)
    b = a.copy()
    b[:1, :] = 255                                                       # one row of ten: mean difference 25.5
    assert SC.last_jump([a, b], 0.0, jump=25.0) == 0.0 and SC.last_jump([a, b], 0.0, jump=26.0) is None


def test_sample_command_goes_through_the_queue_unchanged():
    cmd = SC.sample_cmd("/p/rec.mp4", "/p/out.raw", 24.0, 25.0, (160, 248, 1058, 28))
    assert cmd[cmd.index("-ss") + 1] == "24.000" and "crop=1058:28:160:248" in " ".join(cmd) and "-an" in cmd
    plan = media.plan_remote(cmd, lane="ct0212-nt-pad")
    assert plan["remote_argv"][-1] == "out/out.raw" and any("mini-heavy" in s[0] for s in plan["steps"])


def test_detector_job_keeps_results_and_fails_to_the_safe_side(tmp_path):
    box = (160, 248, 1058, 28)
    sw, sh = SC.sample_size(box[2], box[3])
    jobs = []

    def fake_run(argv, **kw):                           # stands in for ffmpeg on the queue: writes 11 samples, jump after the 7th
        jobs.append(argv)
        frames = [np.full((sh, sw), 60 if k < 7 else 200, dtype=np.uint8) for k in range(11)]
        Path(argv[-1]).write_bytes(b"".join(f.tobytes() for f in frames))

    det = SC.FfmpegSceneCut(tmp_path, lane="x", run=fake_run)
    assert det("rec.mp4", 24.0, 25.0, box) == 24.0 + 6 / SC.SCENE_FPS
    assert det("rec.mp4", 24.0, 25.0, box) == 24.0 + 6 / SC.SCENE_FPS and len(jobs) == 1   # the second ask is not a new job
    assert list(tmp_path.iterdir()) == []                                # own temporary file removed

    def broken(argv, **kw):
        raise subprocess.CalledProcessError(1, argv)

    bad = SC.FfmpegSceneCut(tmp_path, lane="x", run=broken)
    assert bad("rec.mp4", 24.0, 25.0, box) is None and bad.failed == 1  # no answer = the full margin
