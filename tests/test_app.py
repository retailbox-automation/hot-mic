"""Offline tests for the Hot Mic screen, the local server, the static export and `check` (no network, no ffmpeg)."""
import json
import threading
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

from hotmic.app import check as CK
from hotmic.app import frames as FR
from hotmic.app import page as PG
from hotmic.app import server as SV


def sample_report():
    return {
        "source": "mtgC.mp4", "duration": 57.25, "frame": [1280, 720], "verdict": "hold", "clean_copy": "mtgC.clean.mp4",
        "findings": [
            {"kind": "card_on_screen", "start": 28.5, "end": 32.5, "value": "5105105105105100",
             "evidence": "5105 1051 0510 5100", "confirmed": True, "reason": "Luhn-valid mastercard number (16 digits)"},
            {"kind": "password_on_screen", "start": 32.5, "end": 40.5, "value": "Copper-Field-31",
             "evidence": 'password: "Copper-Field-31"', "confirmed": True, "reason": "a value right after a password word"},
            {"kind": "spoken_password", "start": 36.0, "end": 40.0, "value": "K9ZQ7",
             "evidence": "The admin password for this box is spelled K 9 Z Q 7", "confirmed": True, "reason": "password"},
            {"kind": "spoken_card", "start": 50.0, "end": 52.0, "value": "4000", "evidence": "order four thousand",
             "confirmed": False, "reason": "4 digits — not a card number length"},
        ],
        "exit": {"t": 45.0, "externals": ["hana morita"], "reason": "last external participant left at 45.0s"},
        "mask": {"mute": [[33.0, 41.0]], "cut_at": 45.0, "actions": ["mute 36.0–40.0s (spoken_password)"],
                 "blur": [{"start": 27.5, "end": 33.5, "x": 132, "y": 276, "w": 732, "h": 216, "finding": 0},
                          {"start": 31.5, "end": 41.5, "x": 220, "y": 268, "w": 528, "h": 46, "finding": 1}]},
        "mask_check": {"rounds": 2, "clean_of_secrets": True, "log": [
            {"round": 0, "leaks": [{"finding": 2, "how": "heard"}], "widen_s": {"2": 2.5},
             "heard": [{"span": [31.0, 43.0], "said": "spelled K nine", "values": ["K9"], "usd": 0.0002}],
             "seen": [{"t": 30.5, "readable": [], "usd": 0.0003}]},
            {"round": 1, "leaks": [], "widen_s": {"2": 2.5},
             "heard": [{"span": [28.5, 45.0], "said": "", "values": [], "usd": 0.0002}],
             "seen": [{"t": 30.5, "readable": [], "usd": 0.0003}]}]},
        "cost_usd": 0.0041, "calls": [], "chunks": [[0, 57.25]], "audio_windows": 8, "silent_windows": 1,
    }


def test_moments_group_and_hide_the_secret():
    ms = PG.moments(sample_report())
    assert [m["kind"] for m in ms] == ["card_on_screen", "password_on_screen", "spoken_password", "after_guest"]
    assert ms[0]["sub"] == "test card •••• 5100 · passes Luhn check" and ms[0]["action"] == "Blur area"
    assert ms[2]["sub"] == "heard: “The admin password for this box is spelled …”" and ms[2]["action"] == "Mute audio"
    assert ms[3]["sub"] == "12 seconds of internal talk" and ms[3]["action"] == "Cut tail"
    page = PG.render(sample_report(), mode="static")
    for secret in ("Copper-Field-31", "K9ZQ7", "K 9 Z Q 7", "5105 1051", "5105105105105100"):
        assert secret not in page
    assert "4 moments should not leave" in page and "Held — not sent yet" in page and "Sample data" in page


def test_recheck_tells_the_widening_story():
    rc = PG.recheck(sample_report())
    assert rc["ran"] and rc["clean"] and rc["widened"] and len(rc["rounds"]) == 2
    assert rc["rounds"][0]["leaks"] == ["part of the password was still audible → mute widened by 2.5 s on each side"]
    page = PG.render(sample_report())
    assert "Ember re-watched and re-listened to the clean copy" in page and "caught a gap in its own mask" in page


def test_send_blocked_when_recheck_not_clean():
    rep = sample_report()
    rep["mask_check"]["clean_of_secrets"] = False
    assert 'id="send" disabled' in PG.render(rep, mode="server")
    assert 'id="send" disabled' not in PG.render(sample_report(), mode="server")
    assert 'id="send" disabled' in PG.render(sample_report(), mode="report")


def test_frame_plan_crops_screen_moments_and_skips_cut_frames():
    p = FR.plan(sample_report())
    m = p["moments"]
    assert m[0]["rect"] == (132, 276, 732, 216) and m[0]["after"] == 30.5
    assert m[2]["rect"] is None
    assert m[3]["before"] == 48.0 and m[3]["after"] == 44.6        # tail: after the exit in the original; last kept frame
    box = FR.crop_box((220, 268, 528, 46), 1280, 720)
    assert abs((box[2] - box[0]) / (box[3] - box[1]) - 1.6) < 0.02 and box[0] >= 0 and box[2] <= 1280


def _fake_grab(which, times):
    return [Image.new("RGB", (1280, 720), (200, 30, 30) if which == "original" else (30, 30, 200)) for _ in times]


def make_run(tmp_path):
    rep = sample_report()
    rep["app"] = {"title": "Design review", "date": "Tue, Dec 1", "original_name": "mtgC.mp4",
                  "frames": FR.build(rep, tmp_path, _fake_grab)}
    (tmp_path / "report.json").write_text(json.dumps(rep))
    (tmp_path / "mtgC.clean.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"0" * 1000)
    return rep


def test_server_serves_page_frames_video_ranges_and_send(tmp_path):
    rep = make_run(tmp_path)
    assert sorted(p.name for p in (tmp_path / "frames").iterdir()) == [
        "m0_after.jpg", "m0_before.jpg", "m1_after.jpg", "m1_before.jpg", "m2_after.jpg", "m2_before.jpg",
        "m3_after.jpg", "m3_before.jpg", "thumb.jpg"]
    httpd = SV.ThreadingHTTPServer(("127.0.0.1", 0), SV.make_handler(rep, tmp_path, tmp_path / "outbox"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        html = urllib.request.urlopen(base + "/").read().decode()
        assert "Send clean version" in html and "frames/m0_before.jpg" in html
        assert urllib.request.urlopen(base + "/frames/m0_after.jpg").headers["Content-Type"] == "image/jpeg"
        req = urllib.request.Request(base + "/media/clean.mp4", headers={"Range": "bytes=0-9"})
        r = urllib.request.urlopen(req)
        assert r.status == 206 and len(r.read()) == 10
        for bad in ("/frames/../report.json", "/media/../report.json", "/etc/passwd"):
            with pytest.raises(urllib.error.HTTPError):
                urllib.request.urlopen(base + bad)
        d = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/send", method="POST")).read())
        box = Path(d["path"])
        assert box.parent == tmp_path / "outbox"
        msg = (box / "message.txt").read_text()
        assert msg.startswith("To: client@example.com") and "Attachment: mtgC.clean.mp4" in msg
        assert (box / "mtgC.clean.mp4").exists() and "re-checked" in (box / "recipient-report.txt").read_text()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_export_is_static_relative_and_marked_replay(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    make_run(run)
    (run / "report.json").write_text(json.dumps({**json.loads((run / "report.json").read_text()),
                                                 "app": {**json.loads((run / "report.json").read_text())["app"],
                                                         "source_path": str(tmp_path / "secret-folder" / "x.mp4")}}))
    dest = SV.export(run, tmp_path / "site", note="Replay of a recorded run on Dec 2 — no live model calls")
    html = (dest / "index.html").read_text()
    rep = json.loads((dest / "report.json").read_text())
    assert rep["replayed"] is True and "secret-folder" not in (dest / "report.json").read_text()
    assert str(tmp_path) not in html and "Replay of a recorded run on Dec 2" in html
    assert 'const MODE="static"' in html and "fetch(" in html               # static: the button never calls fetch
    assert (dest / "media" / "mtgC.clean.mp4").exists() and (dest / "frames" / "thumb.jpg").exists()
    assert (dest / "recipient-report.txt").read_text().startswith("This recording was checked by Hot Mic")


def test_check_writes_report_page_and_log(tmp_path, monkeypatch):
    rec = tmp_path / "mtgC.mp4"
    rec.write_bytes(b"0")
    out = tmp_path / "out"

    def fake_scan(path, out_dir, **kw):
        assert kw["do_mask"] is True and kw["heavy"] is False and kw["work_dir"] == out_dir / "work"
        return sample_report()

    monkeypatch.setattr(CK.S, "scan", fake_scan)
    monkeypatch.setattr(CK.FR, "ffmpeg_grab", lambda *a, **k: _fake_grab)
    monkeypatch.setattr(CK.shutil, "which", lambda b: "/usr/bin/" + b)
    lines = []
    rep = CK.check(rec, out, title="Design review", date="Tue, Dec 1", ember=object(), echo=lines.append)
    log = "\n".join(lines)
    assert "Findings, each checked by code:" in log and "rejected" in log and "round 2" in log
    assert "HELD — not sent · 4 moment(s)" in log
    assert rep["total_usd"] == pytest.approx(0.0041 + 0.001) and rep["replayed"] is False
    assert (out / "report.json").exists() and (out / "recipient-report.txt").exists()
    assert "<script></script>" in (out / "report.html").read_text()      # report.html needs no server


def test_check_refuses_without_ffmpeg(tmp_path, monkeypatch):
    rec = tmp_path / "a.mp4"
    rec.write_bytes(b"0")
    monkeypatch.setattr(CK.shutil, "which", lambda b: None)
    with pytest.raises(SystemExit, match="ffmpeg"):
        CK.check(rec, tmp_path / "o", ember=object())


def test_cli_help_has_no_internal_names(capsys):
    from hotmic.__main__ import main
    for args in (["--help"], ["check", "--help"], ["serve", "--help"], ["export", "--help"]):
        with pytest.raises(SystemExit):
            main(args)
    out = capsys.readouterr().out.lower()
    for word in ("mini", "vault", "infisical", "queue"):
        assert word not in out


def test_maskall_masks_held_reports_once(tmp_path, monkeypatch):
    from hotmic import evaluate as E
    from hotmic.tools import maskall as MA
    (tmp_path / "results" / "t1").mkdir(parents=True)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "canaries.json").write_text(json.dumps({"recordings": {"a": {}, "b": {}}, "canaries": []}))
    held, clear = sample_report(), {**sample_report(), "verdict": "clear"}
    for k in ("mask_check", "clean_copy"):
        held.pop(k)
    (tmp_path / "results" / "t1" / "a.report.json").write_text(json.dumps(held))
    (tmp_path / "results" / "t1" / "b.report.json").write_text(json.dumps(clear))
    monkeypatch.setattr(E, "HERE", tmp_path)
    monkeypatch.setattr(E, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(E, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(E, "CORPUS", tmp_path / "corpus")
    monkeypatch.setattr(MA.S, "default_client", lambda: "ember")
    calls = []

    def fake_mask(ember, path, rep, out_dir, heavy, work, scene_cut=None):
        calls.append((path.name, heavy, work.exists()))
        detectors.append(scene_cut)
        rep["mask_check"], rep["clean_copy"] = sample_report()["mask_check"], "a.clean.mp4"

    detectors = []
    monkeypatch.setattr(MA.S, "mask_and_check", fake_mask)
    MA.main(["--tag", "t1"])
    assert len(detectors) == 1 and detectors[0] is not None       # the picture-jump detector is on by default
    proofs = []
    import hotmic.tools.proof as P
    monkeypatch.setattr(P, "main", lambda *a: proofs.append([Path(x).name for x in a]))
    MA.main(["--tag", "t1", "--proof-dir", str(tmp_path / "proof")])   # second run reuses a.mask.json
    assert calls == [("a.mp4", True, True)]
    assert proofs == [["a.final-report.json", "a.mp4", "a.clean.mp4", "proof"]]
    assert json.loads((tmp_path / "proof" / "a-mask-check.json").read_text())["rounds"] == 2
    md = (tmp_path / "results" / "t1" / "MASK.md").read_text()
    assert "1 of 1 held recordings clean after the re-check" in md and "widened in 1" in md


def test_exported_folder_serves_its_own_videos(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    make_run(run)
    orig = tmp_path / "orig.mp4"
    orig.write_bytes(b"\0\0\0\x18ftypmp42" + b"1" * 500)
    demo = SV.export(run, tmp_path / "demo", original=orig)
    rep = SV.load(demo)
    assert rep["app"]["original_url"] == "media/mtgC.mp4" and rep["app"]["clean_url"] == "media/mtgC.clean.mp4"
    m = SV.media_paths(rep, demo)
    assert m["original"] == demo / "media" / "mtgC.mp4" and m["clean"] == demo / "media" / "mtgC.clean.mp4"
    again = SV.export(demo, tmp_path / "site")                       # export of the bundled demo keeps the videos
    assert (again / "media" / "mtgC.mp4").read_bytes() == orig.read_bytes()
    assert SV.media_paths({"app": {"original_url": "../../etc/x.mp4"}}, demo) == {}


def test_check_tight_start_zeroes_spoken_margin_only_for_this_run(tmp_path, monkeypatch):
    from hotmic import mask as M
    rec = tmp_path / "mtgC.mp4"
    rec.write_bytes(b"0")
    seen = []

    def fake_scan(path, out_dir, **kw):
        seen.append((M.SPOKEN_PAD_BEFORE, M.SPOKEN_PAD_AFTER))
        return sample_report()

    monkeypatch.setattr(CK.S, "scan", fake_scan)
    monkeypatch.setattr(CK.FR, "ffmpeg_grab", lambda *a, **k: _fake_grab)
    monkeypatch.setattr(CK.shutil, "which", lambda b: "/usr/bin/" + b)
    before = (M.SPOKEN_PAD_BEFORE, M.SPOKEN_PAD_AFTER)
    lines = []
    rep = CK.check(rec, tmp_path / "out", ember=object(), echo=lines.append, tight_start=True)
    assert seen == [(0.0, 0.0)] and (M.SPOKEN_PAD_BEFORE, M.SPOKEN_PAD_AFTER) == before
    assert rep["tight_start"]["default_spoken_pad_s"] == list(before)
    assert "--tight-start" in lines[2] and "tight mask" in (tmp_path / "out" / "report.html").read_text()


def test_demo_site_two_runs_with_tabs_static_and_served(tmp_path):
    normal, stress = tmp_path / "normal-run", tmp_path / "stress-run"
    for d in (normal, stress):
        d.mkdir()
        make_run(d)
    rep = json.loads((stress / "report.json").read_text())
    rep["tight_start"] = {"spoken_pad_s": [0.0, 0.0], "default_spoken_pad_s": [3.0, 1.0]}
    (stress / "report.json").write_text(json.dumps(rep))
    site = SV.export_demo({"normal": normal, "stress": stress}, tmp_path / "site", note="Replay of a recorded run on Dec 2")
    top = (site / "index.html").read_text()
    assert 'url=normal/index.html' in top                                   # Normal run opens first
    n, s = (site / "normal" / "index.html").read_text(), (site / "stress" / "index.html").read_text()
    assert '<a href="../normal/index.html" class=on>Normal run</a>' in n and "../stress/index.html" in n
    assert '<a href="../stress/index.html" class=on>Stress test</a>' in s
    assert "shifted on purpose" in s and "shifted on purpose" not in n
    for f in site.rglob("*"):
        if f.suffix in (".html", ".json", ".txt"):
            assert str(tmp_path) not in f.read_text()
    import functools
    httpd = SV.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SV.SimpleHTTPRequestHandler, directory=str(site)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        assert "Normal run" in urllib.request.urlopen(base + "/normal/index.html").read().decode()
        assert urllib.request.urlopen(base + "/stress/frames/m0_before.jpg").status == 200
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_check_stress_shift_moves_only_spoken_mute_and_is_labelled(tmp_path, monkeypatch):
    from hotmic import mask as M
    rec = tmp_path / "mtgC.mp4"
    rec.write_bytes(b"0")
    planned = []

    def fake_scan(path, out_dir, **kw):
        confirmed = [f for f in sample_report()["findings"] if f["confirmed"]]
        planned.append(M.plan(confirmed, 45.0, 57.25, 1280, 720))
        return sample_report()

    monkeypatch.setattr(CK.S, "scan", fake_scan)
    monkeypatch.setattr(CK.FR, "ffmpeg_grab", lambda *a, **k: _fake_grab)
    monkeypatch.setattr(CK.shutil, "which", lambda b: "/usr/bin/" + b)
    plan = M.plan
    lines = []
    rep = CK.check(rec, tmp_path / "out", ember=object(), echo=lines.append, stress_shift=6.0)
    assert M.plan is plan                                           # restored after the run
    assert planned[0].mute == [(36.0 + 6 - M.SPOKEN_PAD_BEFORE, 40.0 + 6 + M.SPOKEN_PAD_AFTER)]
    blur = M.plan([f for f in sample_report()["findings"] if f["confirmed"]], 45.0, 57.25, 1280, 720).blur
    assert [(b["start"], b["end"]) for b in planned[0].blur] == [(b["start"], b["end"]) for b in blur]
    assert rep["stress_shift_s"] == 6.0 and any("deliberately shifted by 6 s" in x for x in lines)
    assert "Stress test: mute shifted 6 s on purpose to mimic timestamp drift." in (tmp_path / "out" / "report.html").read_text()


def test_recheck_reports_each_rounds_own_widening_step():
    rep = sample_report()
    log = rep["mask_check"]["log"]
    log.insert(1, {**log[0], "round": 1, "widen_s": {"2": 5.0}})
    log[2]["round"] = 2
    log[2]["widen_s"] = {"2": 5.0}
    rc = PG.recheck(rep)
    assert rc["rounds"][0]["leaks"] == ["part of the password was still audible → mute widened by 2.5 s on each side"]
    assert rc["rounds"][1]["leaks"] == ["part of the password was still audible → mute widened by 2.5 s on each side (5 s in total)"]


def test_round_quotes_never_show_a_found_secret_and_card_shows_applied_mute():
    assert PG.mask_values("is spelled K 9 Z Q 7. Okay", ["K9ZQ7"]) == "is spelled K • • • •. Okay"
    assert PG.mask_values("spelled K 9 Z.", ["K9ZQ7"]) == "spelled K • •."
    assert PG.mask_values("password Copper-Field-31 here", ["Copper-Field-31"]) == "password C•••••-•••••-•• here"
    assert PG.mask_values("and the mail settings live", ["K9ZQ7"]) == "and the mail settings live"
    rep = sample_report()
    rep["mask_check"]["log"][0]["heard"][0]["said"] = "the password is spelled K 9 Z Q 7"
    rep["mask"]["mute"] = [[33.0, 50.0]]
    html = PG.render(rep, mode="static")
    assert "K 9 Z" not in html and "K • • • •" in html
    assert "muted in the clean copy: 00:33–00:45 (then the tail is cut)" in html


def test_evaluate_uses_in_repo_recordings_runs_locally_and_skips_missing(tmp_path, monkeypatch, capsys):
    import sys
    from hotmic import evaluate as E
    from hotmic import scan as SC
    (tmp_path / "data" / "recordings" / "dev").mkdir(parents=True)
    (tmp_path / "data" / "recordings" / "dev" / "mtgA.mp4").write_bytes(b"0")
    truth = {"recordings": {"mtgA": {}, "big": {}},
             "canaries": [{"id": "c1", "rec": "mtgA", "kind": "spoken_password", "start": 36.0, "end": 40.0},
                          {"id": "c2", "rec": "big", "kind": "card_on_screen", "start": 1.0, "end": 2.0}]}
    (tmp_path / "data" / "canaries.json").write_text(json.dumps(truth))
    monkeypatch.setattr(E, "TRUTH", tmp_path / "data" / "canaries.json")
    monkeypatch.setattr(E, "IN_REPO", tmp_path / "data" / "recordings")
    monkeypatch.setattr(E, "CORPUS", tmp_path / "nowhere")
    monkeypatch.setattr(E, "SRC", tmp_path / "nowhere")
    monkeypatch.setattr(E, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(E.shutil, "which", lambda b: None)
    seen = []

    def fake_scan(path, out, fps=None, heavy=True):
        seen.append((path.name, heavy))
        out.mkdir(parents=True, exist_ok=True)
        rep = {**sample_report(), "source": path.name}
        (out / f"{path.stem}.report.json").write_text(json.dumps(rep))
        return rep

    monkeypatch.setattr(SC, "scan", fake_scan)
    monkeypatch.setattr(sys, "argv", ["evaluate", "run", "--tag", "t"])
    E.main()
    out = capsys.readouterr().out
    assert seen == [("mtgA.mp4", False)] and "skip big" in out
    s = json.loads((tmp_path / "results" / "t" / "SCORE.json").read_text())
    assert s["total"] == 1 and s["found"] == 1


def test_recheck_count_needs_every_held_mask_and_fills_readme(tmp_path):
    from hotmic.tools import recheck_count as RC
    res = tmp_path / "results"
    for tag in ("v", "h"):
        (res / tag).mkdir(parents=True)
    held = sample_report()
    widened = {k: held[k] for k in ("mask", "mask_check", "clean_copy", "verdict")}
    once = {**widened, "mask_check": {"rounds": 1, "clean_of_secrets": True, "log": [{"leaks": [], "heard": [], "seen": []}]}}
    (res / "v" / "a.report.json").write_text(json.dumps(held))
    (res / "v" / "b.report.json").write_text(json.dumps({**held, "verdict": "clear"}))
    (res / "h" / "c.report.json").write_text(json.dumps(held))
    (res / "v" / "a.mask.json").write_text(json.dumps(widened))
    with pytest.raises(SystemExit, match="h/c"):
        RC.count(["v", "h"], res)                      # a held recording without its re-check stops the count
    (res / "h" / "c.mask.json").write_text(json.dumps(once))
    c = RC.count(["v", "h"], res)
    assert (c["k"], c["n"], c["clean"]) == (1, 2, 2)
    readme = tmp_path / "README.md"
    readme.write_text(f"top\n{RC.START}\nre-check widened the mask in K of N real runs\n{RC.END}\nbottom\n")
    RC.write(readme, RC.sentence(c))
    text = readme.read_text()
    assert "in 1 of 2 held recordings" in text and "K of N" not in text and text.endswith("bottom\n")
    with pytest.raises(SystemExit):
        RC.write(_no_markers(tmp_path), "x")


def _no_markers(tmp_path):
    p = tmp_path / "plain.md"
    p.write_text("no markers here\n")
    return p


def test_check_findings_from_reuses_detection_and_only_remasks(tmp_path, monkeypatch):
    rec = tmp_path / "mtgC.mp4"
    rec.write_bytes(b"0")
    old = tmp_path / "old"
    old.mkdir()
    earlier = {**sample_report(), "source": "mtgC.mp4", "app": {"title": "x"}, "total_usd": 9.0}
    (old / "report.json").write_text(json.dumps(earlier))
    monkeypatch.setattr(CK.S, "scan", lambda *a, **k: pytest.fail("no new detection with --findings-from"))
    calls = []

    def fake_mask(ember, path, rep, out_dir, heavy, work):
        calls.append((path.name, "mask_check" in rep, work == out_dir / "work" and work.is_dir()))
        rep["mask_check"], rep["clean_copy"] = sample_report()["mask_check"], "mtgC.clean.mp4"

    monkeypatch.setattr(CK.S, "mask_and_check", fake_mask)
    monkeypatch.setattr(CK.FR, "ffmpeg_grab", lambda *a, **k: _fake_grab)
    monkeypatch.setattr(CK.shutil, "which", lambda b: "/usr/bin/" + b)
    lines = []
    rep = CK.check(rec, tmp_path / "out", ember=object(), echo=lines.append, findings_from=old)
    assert calls == [("mtgC.mp4", False, True)]                     # old re-check dropped, a new one made
    assert rep["findings"] == earlier["findings"] and rep["findings_from"] == "old"
    assert rep["total_usd"] == pytest.approx(rep["cost_usd"] + rep["recheck_usd"])
    assert any("no new detection" in x for x in lines)
    other = tmp_path / "mtgA.mp4"
    other.write_bytes(b"0")
    with pytest.raises(SystemExit):
        CK.check(other, tmp_path / "out2", ember=object(), echo=lines.append, findings_from=old)
