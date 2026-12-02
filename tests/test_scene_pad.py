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
    (src, t0, t1, box), after_a = seen                               # first the margin, then the short window after the model's time
    b = mp.blur[0]
    assert (src, t0, t1) == ("rec.mp4", A - M.SCREEN_PAD, A) and box == (b["x"], b["y"], b["w"], b["h"])
    assert after_a[1:3] == (A, A + M.SCENE_AHEAD) and after_a[3] == box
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


def window_detector(*jumps):
    """Stands in for the real detector: the last of the given jump times that lies inside the asked window."""
    return lambda src, t0, t1, box: max([j for j in jumps if t0 <= j <= t1], default=None)


def test_jump_outside_the_windows_changes_nothing():
    for t in (A - M.SCREEN_PAD - 2.0, A - M.SCREEN_PAD - 0.01, A + M.SCENE_AHEAD + 0.1, A + 3.0):   # before the margin; well after
        mp = make_plan(window_detector(t))
        assert mp.blur[0]["start"] == A - M.SCREEN_PAD and mp.blur[0]["scene_cut"] is None


def test_jump_just_after_the_models_time_starts_the_blur_at_the_models_time_not_later():
    mp = make_plan(window_detector(A + 0.3))                              # mtgD: the key screen came 0.3 s after the model's time
    b = mp.blur[0]
    assert b["start"] == A and b["start"] < A + 0.3 and b["end"] == B + M.SCREEN_PAD   # on at a: never later than the model's time
    assert b["scene_cut"] == A


def test_a_jump_in_the_margin_beats_a_later_one_after_the_models_time():
    mp = make_plan(window_detector(A - 0.1, A + 0.3))                     # the key's screen began at a - 0.1; typing at a + 0.3
    assert mp.blur[0]["start"] == A - 0.1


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


# ---- the OCR check tool: pure parts -------------------------------------------------------------------------
def test_pad_check_ranges_and_moments():
    from hotmic.tools import pad_check as PC
    blurs = [{"finding": 0}, {"finding": 1}]
    findings = [{"start": 25.0, "end": 29.0}, {"start": 26.0, "end": 30.0}]
    rs = PC.ranges(blurs, findings, 52.0, 2.0)
    assert rs == [(23.5, 31.0)]                                   # two windows that overlap are one range
    ts = PC.times_of(rs, 2.0)
    assert ts[0] == 23.5 and ts[-1] == 31.0 and len(ts) == 16
    cmd = PC.tile_cmd("a.mp4", "o.jpg", rs, 2.0, len(ts), 1)
    assert "tile=1x16" in " ".join(cmd) and "fps=2" in " ".join(cmd)


def test_pad_check_reads_a_piece_of_four_characters_only():
    from hotmic.tools import pad_check as PC
    words = [{"text": "key:", "conf": 90, "line": "1"}, {"text": "7c3f-9a2e", "conf": 90, "line": "1"}]
    assert PC.reads_value(words, PLANTED_KEY_LIKE := "xx7c3f9a2eyy") is True
    assert PC.reads_value(words, "7c3") is False and PC.reads_value([], "7c3f9a2e") is False
    assert PC.trap_lines([{"text": "Account", "conf": 95, "line": "2"}, {"text": "ending", "conf": 95, "line": "2"},
                          {"text": "2210", "conf": 95, "line": "2"}], [r"ending", r"2210"]) is True
    assert PC.trap_lines([{"text": "ending", "conf": 40, "line": "2"}, {"text": "2210", "conf": 40, "line": "2"}],
                         [r"ending", r"2210"]) is False


def test_detector_answers_the_second_window_from_the_samples_of_the_first_job(tmp_path):
    box = (160, 248, 1058, 28)
    sw, sh = SC.sample_size(*box[2:])
    jobs = []

    def fake_run(argv, **kw):          # 16 samples from 24.0 to 25.5; the screen changes between 25.3 and 25.4
        jobs.append(argv)
        t = [float(argv[argv.index("-ss") + 1]), float(argv[argv.index("-t") + 1])]
        n = int(round(t[1] * SC.SCENE_FPS)) + 1
        frames = [np.full((sh, sw), 60 if 24.0 + k / 10 < 25.35 else 200, dtype=np.uint8) for k in range(n)]
        Path(argv[-1]).write_bytes(b"".join(f.tobytes() for f in frames))

    det = SC.FfmpegSceneCut(tmp_path, lane="x", run=fake_run, lookahead=0.5)
    assert det("rec.mp4", 24.0, 25.0, box) is None                       # nothing in the margin
    assert abs(det("rec.mp4", 25.0, 25.5, box) - 25.3) < 1e-9            # the jump after the model's time, same job
    assert len(jobs) == 1
    assert det("rec.mp4", 40.0, 41.0, box) is None and len(jobs) == 2    # a window outside the kept range is a new job


def test_a_jump_early_in_the_margin_beats_a_scroll_after_the_models_time():
    mp = make_plan(window_detector(A - 0.7, A + 0.3))                     # the key's screen began at a - 0.7; the window then scrolls at a + 0.3
    assert mp.blur[0]["start"] == A - 0.7 and mp.blur[0]["start"] != A


def test_a_detector_that_finds_nothing_anywhere_leaves_the_full_margin():
    asked = []
    mp = make_plan(lambda *args: asked.append(args))                      # None on every window
    assert len(asked) == 2                                               # the margin and the window after the model's time were both asked
    assert mp.blur[0]["start"] == A - M.SCREEN_PAD and mp.blur[0]["scene_cut"] is None
