"""Hot Mic core: deterministic checks, the participant rule, mask commands, scoring, detect with a fake API."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from conftest import chat_ok
from hotmic import detect as D
from hotmic import evaluate as E
from hotmic import mask as M
from hotmic.verify import (check_card, check_key, check_password, last_external_exit, luhn_ok, verify_finding,
                           words_to_digits)


# ---------- cards ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("num", ["4242 4242 4242 4242", "5555 5555 5555 4444", "3782 822463 10005",
                                 "6011 1111 1111 1117", "4000 0566 5566 5556", "4111-1111-1111-1111"])
def test_network_test_cards_pass(num):
    ok, why = check_card(num)
    assert ok, why


@pytest.mark.parametrize("num,why", [("4716 0093 2210 5587", "Luhn"), ("Visa ending 4242", "masked"),
                                     ("•••• •••• •••• 4242", "masked"), ("3021 7752", "digits"),
                                     ("9999 9999 9999 9995", "network")])
def test_non_cards_rejected(num, why):
    ok, reason = check_card(num)
    assert not ok and why.lower() in reason.lower()


def test_spoken_card_words():
    assert words_to_digits("four one one one, one one one one, double one one one, one one one one") == "4111111111111111"
    ok, _ = check_card("four one one one one one one one one one one one one one one one", spoken=True)
    assert ok
    assert luhn_ok("79927398713") and not luhn_ok("79927398710")


def test_spoken_card_falls_back_to_evidence():
    f = {"kind": "spoken_card", "value": "the test card", "start": 1, "end": 5,
         "evidence": "Use the card four one one one, one one one one, one one one one, one one one one, expiry oh nine"}
    assert verify_finding(f).confirmed


# ---------- keys ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("val", ["AKIAIOSFODNN7EXAMPLE", "-----BEGIN RSA PRIVATE KEY-----",
                                 "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJvcHMtZGVtbyJ9.abc",
                                 "AIzaSyD3m0-C4n4ryK3yF0rH0tM1cT3stXyZ12",
                                 "postgres://admin:Canary-Pass-9@db.internal:5432/app"])
def test_key_formats(val):
    ok, why = check_key(val)
    assert ok, why


def test_aws_secret_needs_context_and_signature_is_not_a_key():
    secret = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
    assert check_key(secret, "aws_secret_access_key = " + secret)[0]
    sig = "kQ3x9vT2cNw8bLr5pYzA1sDf6GhJ0mUoEiR7tWqXy4cZ"
    ok, why = check_key(sig, "rcpt_req_x9 sig=" + sig)
    assert not ok and "signature" in why


# ---------- passwords -----------------------------------------------------------------------------------
def test_spoken_password_confirmed():
    ok, why = check_password("Copper Falcon 42", "Also, the staging password is still Copper Falcon forty two.")
    assert ok, why
    ok, _ = check_password("739158", "And the PIN for the test account is seven, three, nine, one, five, eight.")
    assert ok


@pytest.mark.parametrize("val,ev", [("reset link", "we email a password reset link"),
                                    ("", "the password is on the sticky note"),
                                    ("••••••", "password: ••••••"),
                                    ("Blue Harbor 77", "Blue Harbor is the name of the dock")])
def test_password_mentions_rejected(val, ev):
    assert not check_password(val, ev)[0]


def test_env_line_with_password_is_a_key():
    f = {"kind": "key_on_screen", "value": "DATABASE_URL=postgres://admin:Canary-Pass-9@db.internal:5432/app",
         "evidence": "DATABASE_URL=postgres://admin:Canary-Pass-9@db.internal:5432/app", "start": 1, "end": 2}
    assert verify_finding(f).confirmed


def test_unknown_kind_left_for_human():
    v = verify_finding({"kind": "other_secret", "value": "x", "evidence": "y"})
    assert not v.confirmed and "human" in v.reason


# ---------- participant rule ----------------------------------------------------------------------------
def test_exit_after_last_external():
    ev = [{"t": 0, "event": "present", "name": "Sam Keane", "org": "RetailBox"},
          {"t": 0, "event": "present", "name": "Mei Lin", "org": "Harbor & Pine"},
          {"t": 0, "event": "present", "name": "Tom Becker", "org": "Harbor & Pine"},
          {"t": 25, "event": "left", "name": "Tom Becker", "org": "Harbor & Pine"},   # Mei still here
          {"t": 49.4, "event": "left", "name": "Mei Lin", "org": "Harbor & Pine"}]
    ex = last_external_exit(ev)
    assert ex.t == 49.4 and ex.externals == ["mei lin", "tom becker"]


def test_exit_org_from_tile_label_and_rejoin():
    ev = [{"t": 1, "event": "present", "name": "Raj Patel (Lumen Freight)"},
          {"t": 1, "event": "present", "name": "Maren Ashby"},
          {"t": 30, "event": "left", "name": "Raj Patel (Lumen Freight)"},
          {"t": 40, "event": "joined", "name": "Raj Patel (Lumen Freight)"}]
    assert last_external_exit(ev).t is None           # he came back: nothing to cut
    ev.append({"t": 55, "event": "left", "name": "Raj Patel"})
    assert last_external_exit(ev).t == 55


def test_no_externals_no_cut():
    ev = [{"t": 0, "event": "present", "name": "Maren Ashby", "org": "RetailBox"},
          {"t": 9, "event": "left", "name": "Maren Ashby", "org": "RetailBox"}]
    ex = last_external_exit(ev)
    assert ex.t is None and "no external" in ex.reason


# ---------- mask ----------------------------------------------------------------------------------------
def test_mask_plan_and_command():
    confirmed = [{"kind": "spoken_password", "start": 10, "end": 12},
                 {"kind": "spoken_card", "start": 11.5, "end": 14},
                 {"kind": "card_on_screen", "start": 30, "end": 36, "box": [600, 550, 930, 830]},
                 {"kind": "key_on_screen", "start": 50, "end": 52, "box": None}]
    mp = M.plan(confirmed, exit_t=70.0, duration=90.0, frame_w=1920, frame_h=1080)
    assert mp.mute == [(7.0, 15.0)]                    # 3 s before / 1 s after, overlapping spans merged
    assert mp.blur[0]["x"] % 2 == 0 and mp.blur[0]["w"] > (930 - 600) / 1000 * 1920
    assert mp.blur[1]["w"] == 1920 and mp.blur[1]["h"] == 1080   # no box: blur the whole frame
    assert mp.cut_at == 70.0
    cmd = M.ffmpeg_cmd("in.mp4", "out.mp4", mp)
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "volume=enable='between(t,7.00,15.00)':volume=0" in fc
    assert fc.count("boxblur") == 2 and "between(t,29.00,37.00)" in fc
    assert cmd[cmd.index("-t") + 1] == "70.00" and cmd[-1] == "out.mp4"


def test_mask_nothing_to_do_keeps_streams():
    mp = M.plan([], exit_t=None, duration=60, frame_w=1280, frame_h=720)
    cmd = M.ffmpeg_cmd("a.mp4", "b.mp4", mp)
    assert "-filter_complex" not in cmd and "-t" not in cmd and cmd[cmd.index("-map") + 1] == "0:v"


def test_box_fraction_and_garbage():
    assert M.box_px([0.1, 0.1, 0.5, 0.3], 1000, 1000) is not None
    assert M.box_px([500, 500, 400, 600], 1920, 1080) is None
    assert M.box_px([1, 2, 3], 1920, 1080) is None


# ---------- chunks and merge ----------------------------------------------------------------------------
def test_plan_chunks():
    assert D.plan_chunks(200) == [(0.0, 200)]
    spans = D.plan_chunks(700, chunk_s=300, overlap_s=8)
    assert spans[0] == (0.0, 300) and spans[1][0] == 292 and spans[-1][1] == 700
    assert all(b - a <= 300 for a, b in spans)


def test_merge_overlapping_duplicates():
    f = [{"kind": "card_on_screen", "value": "4242 4242", "start": 295, "end": 300},
         {"kind": "card_on_screen", "value": "42424242", "start": 296, "end": 302},
         {"kind": "card_on_screen", "value": "5555", "start": 296, "end": 302}]
    out = D.merge_findings(f)
    assert len(out) == 2 and out[0]["end"] == 302


# ---------- detect with a fake API (no network, no media decode) ----------------------------------------
def test_detect_offsets_and_request_shape(api, make_client, tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"\x00" * 2048)
    body = {"participants": [{"t": 3, "event": "present", "name": "Raj Patel", "org": "Lumen Freight"}],
            "findings": [{"start": 10.0, "end": 400.0, "kind": "card_on_screen", "value": "4242 4242 4242 4242",
                          "evidence": "Card number 4242 4242 4242 4242", "box": [600, 550, 930, 830]}]}
    api.add("/chat/completions", body=chat_ok(json.dumps(body), prompt=8000, completion=200))
    ember = make_client(lane="hotmic-test", budget="0.50")
    det = D.detect(ember, clip, chunks=[D.Chunk(clip, 300.0, 30.0)])
    f = det.findings[0]
    assert f["start"] == 310.0 and f["end"] == 330.0          # clamped to the chunk, shifted by its offset
    assert det.participants[0]["t"] == 303.0
    req = api.calls[-1]["body"]
    assert req["response_format"]["type"] == "json_schema" and req["reasoning_effort"] == "minimal"
    content = req["messages"][0]["content"]
    assert content[1]["type"] == "video_url" and "secret" in content[0]["text"]
    assert det.usd > 0


# ---------- scoring -------------------------------------------------------------------------------------
def _rep(findings, exit_t=None, dur=60.0):
    return {"findings": findings, "exit": {"t": exit_t, "reason": "x"}, "duration": dur, "cost_usd": 0.001}


def test_score_hits_misses_and_false_positives():
    truth = {"canaries": [
        {"id": "c1", "rec": "a", "kind": "card_on_screen", "start": 10, "end": 16},
        {"id": "c2", "rec": "a", "kind": "spoken_password", "start": 30, "end": 33},
        {"id": "c3", "rec": "m", "kind": "after_guest", "start": 50, "end": 80},
        {"id": "c4", "rec": "m", "kind": "spoken_password", "start": 60, "end": 64}]}
    reports = {
        "a": _rep([{"kind": "card_on_screen", "start": 12, "end": 15, "confirmed": True, "reason": "luhn"},
                   {"kind": "spoken_password", "start": 30, "end": 33, "confirmed": False, "reason": "no value"},
                   {"kind": "key_on_screen", "start": 45, "end": 46, "confirmed": True, "reason": "fmt"}]),
        "m": _rep([{"kind": "spoken_password", "start": 61, "end": 63, "confirmed": True, "reason": "pw"},
                   {"kind": "spoken_password", "start": 70, "end": 72, "confirmed": True, "reason": "pw"}],
                  exit_t=52.0, dur=80.0),
        "clean": _rep([], exit_t=20.0)}
    s = E.score(truth, reports)
    found = {r["id"]: r["found"] for r in s["rows"]}
    assert found == {"c1": True, "c2": False, "c3": True, "c4": True}
    assert "rejected by code" in next(r["by"] for r in s["rows"] if r["id"] == "c2")
    kinds = sorted(f["kind"] for f in s["fp"])
    assert kinds == ["after_guest", "key_on_screen"]   # the 70 s finding sits inside the true after-guest tail
    assert s["found"] == 3 and s["false_positives"] == 2


def test_truth_file_is_consistent():
    p = Path(E.TRUTH)
    if not p.exists():
        pytest.skip("corpus not built yet")
    t = json.loads(p.read_text())
    assert len(t["canaries"]) == 20
    assert len({c["id"] for c in t["canaries"]}) == 20
    for c in t["canaries"]:
        assert c["end"] > c["start"] and c["rec"] in t["recordings"]
        if c["kind"] == "card_on_screen" or c["kind"] == "spoken_card":
            assert check_card(c["value"])[0]


def test_align_spoken_moves_time_to_transcript_sentence():
    tr = [{"t": 100.0, "said": "Quick note, the admin password for the dashboard is Maple Rocket nineteen."},
          {"t": 140.0, "said": "Under the hood it is one MCP server."},
          {"t": 158.0, "said": "And the PIN for the test account is seven, three, nine, one, five, eight."},
          {"t": 166.0, "said": "Why it matters."}]
    f = [{"kind": "spoken_password", "start": 110.0, "end": 115.0, "value": "739158",
          "evidence": "And the PIN for the test account is seven, three, nine, one, five, eight."},
         {"kind": "card_on_screen", "start": 62.0, "end": 68.0, "value": "4242", "evidence": "4242"}]
    D.align_spoken(f, tr, 179.0)
    assert (f[0]["start"], f[0]["end"]) == (158.0, 166.0) and f[0]["model_time"] == [110.0, 115.0]
    assert f[1]["start"] == 62.0                       # screen findings keep the model's time


# ---------- listen: audio windows ------------------------------------------------------------------------
from hotmic import listen as L  # noqa: E402


def test_windows_cover_with_overlap():
    w = L.windows(30.0, 10, 7)
    assert w[0] == (0.0, 10.0) and w[1] == (7.0, 17.0) and w[-1][1] == 30.0
    assert all(b - a <= 10 for a, b in w)


def test_merge_keeps_longest_value_across_windows():
    f = [{"kind": "spoken_password", "value": "make", "evidence": "password is make", "start": 102.0, "end": 104.0,
          "windows": [14]},
         {"kind": "spoken_password", "value": "Maple Rocket 19", "evidence": "password is Maple Rocket 19",
          "start": 101.0, "end": 105.0, "windows": [15]},
         {"kind": "spoken_password", "value": "739158", "evidence": "PIN is 739158", "start": 160.0, "end": 164.0,
          "windows": [22]}]
    out = L.merge(f)
    assert [x["value"] for x in out] == ["Maple Rocket 19", "739158"] and out[0]["windows"] == [14, 15]


def test_listen_times_from_window_offset_and_skips_silence(api, make_client, tmp_path):
    import numpy as np
    import wave
    sr = 16000
    x = np.zeros(int(24 * sr), dtype=np.int16)
    rng = np.random.default_rng(0)
    x[int(14 * sr):] = (rng.normal(0, 3000, len(x) - int(14 * sr))).astype(np.int16)   # first 14 s silent
    wav = tmp_path / "rec_audio.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes(x.tobytes())
    body = {"said": "the PIN is 739158", "findings": [{"t": 3.0, "kind": "spoken_password", "value": "739158",
                                                        "evidence": "the PIN is 739158"}]}
    api.add("/chat/completions", body=chat_ok(json.dumps(body), prompt=180, completion=60))
    ember = make_client(lane="hotmic-test", budget="0.50")
    res = L.listen(ember, wav, tmp_path / "w", workers=1)
    skipped = [w for w in res["windows"] if w.get("skipped")]
    assert [(w["a"], w["b"]) for w in skipped] == [(0.0, 10.0)]           # only the fully silent window
    called = [w for w in res["windows"] if "call_id" in w]
    assert [w["a"] for w in called] == [7.0, 14.0]
    f = res["findings"]
    assert len(f) == 1 and f[0]["start"] == 10.0 and f[0]["windows"] == [1, 2]   # 7 + 3, merged with 14 + 3
    assert res["usd"] > 0


def test_score_marks_incomplete_listening_invalid():
    truth = {"canaries": [{"id": "c1", "rec": "a", "kind": "spoken_password", "start": 10, "end": 13}]}
    rep = _rep([])
    rep["listen_complete"] = False
    s = E.score(truth, {"a": rep})
    assert s["valid"] is False and s["incomplete"] == ["a"]
    assert "NOT VALID" in E.score_md("t", s)


def test_duplicate_exit_keeps_first_time():
    ev = [{"t": 0, "event": "present", "name": "Mei Lin", "org": "Harbor & Pine"},
          {"t": 0, "event": "present", "name": "Sam Keane", "org": "RetailBox"},
          {"t": 48.0, "event": "left", "name": "Mei Lin", "org": "Harbor & Pine"},
          {"t": 54.0, "event": "present", "name": "Sam Keane", "org": "RetailBox"},
          {"t": 54.0, "event": "left", "name": "Mei Lin", "org": "Harbor & Pine"}]
    assert last_external_exit(ev).t == 48.0


def test_stored_timeline_external_flag():
    ev = [{"t": 0, "event": "present", "name": "raj patel", "external": True},
          {"t": 0, "event": "present", "name": "maren ashby", "external": False},
          {"t": 54.0, "event": "left", "name": "raj patel", "external": True}]
    assert last_external_exit(ev).t == 54.0


def test_password_word_in_previous_window_counts():
    f = {"kind": "spoken_password", "value": "Blue Harvest 77", "evidence": "Blue Harvest seventy seven",
         "start": 20.5, "end": 25.0}
    assert not verify_finding(f).confirmed
    f["context"] = "the network is Retail Guest, and the password is Blue Harvest seventy seven."
    assert verify_finding(f).confirmed


def test_one_finding_matches_one_canary():
    truth = {"canaries": [{"id": "c15", "rec": "m", "kind": "card_on_screen", "start": 29.3, "end": 36.8},
                          {"id": "c16", "rec": "m", "kind": "key_on_screen", "start": 36.8, "end": 42.6}]}
    only_card = {"m": _rep([{"kind": "card_on_screen", "start": 28, "end": 35, "confirmed": True, "reason": "luhn"}])}
    s = E.score(truth, only_card)
    assert [r["found"] for r in s["rows"]] == [True, False]


def test_card_blur_reaches_expiry_and_cvc_below():
    plain = M.box_px([100, 440, 460, 520], 1280, 720)
    card = M.box_px([100, 440, 460, 520], 1280, 720, below=M.CARD_BELOW)
    raw_h = (520 - 440) / 1000 * 720
    assert card[1] == plain[1] and card[3] >= plain[3] + M.CARD_BELOW * raw_h - 2   # same top, 3x its height lower
    assert card[1] + card[3] <= 720                                # clamped to the frame


def test_leaked_detects_partial_secret():
    from hotmic.scan import leaked
    assert leaked("739158", "And the pin for the test account is 739.")
    assert leaked("739158", "seven three nine")
    assert not leaked("739158", "the admin password for the dashboard.")
    assert leaked("Maple Rocket 19", "the password is maple rocket")
    assert not leaked("Maple Rocket 19", "Pay the proven part.")


def test_leaked_screen_values():
    from hotmic.scan import leaked
    secret = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
    assert leaked(secret, "xRfiCYEXAMPLEKEY", min_run=6)
    assert not leaked(secret, "aws_secret_access_key =", min_run=6)
    db = "postgres://admin:Canary-Pass-9@db.internal:5432/app"
    assert leaked(db, "admin:Canary-Pa", min_run=6) and not leaked(db, "LOG_LEVEL=info", min_run=6)
    assert leaked("6011 1111 1111 1117", "6011 1111 11", min_run=6)


# ---------- fixes from the held-out set ho1 (they do not count on ho1) ------------------------------------
def test_hex_key_next_to_key_word():
    ok, why = check_key("7c3f9a2e5b8d1f4a6c9e2b7d0a3f5e8c", "api_key: 7c3f9a2e5b8d1f4a6c9e2b7d0a3f5e8c")
    assert ok, why
    assert not check_key("7c3f9a2e5b8d1f4a6c9e2b7d0a3f5e8c", "commit 7c3f9a2e5b8d1f4a6c9e2b7d0a3f5e8c")[0]


def test_yaml_password_reported_as_key():
    f = {"kind": "key_on_screen", "value": "Copper-Field-31", "evidence": 'password: "Copper-Field-31"',
         "start": 32.5, "end": 40.5}
    assert verify_finding(f).confirmed


def test_stitch_card_read_across_windows():
    f = [{"kind": "spoken_card", "value": "353011133330", "evidence": "It's 3530 1113 3330", "start": 19.0,
          "end": 23.0, "windows": [2]},
         {"kind": "spoken_key", "value": "111333300000", "evidence": "1113 3330 0000", "start": 21.0, "end": 25.0,
          "windows": [3]},
         {"kind": "spoken_password", "value": "paper tiger 11", "evidence": "password is paper tiger 11",
          "start": 44.6, "end": 48.6, "windows": [6]}]
    out = L.stitch_numbers(f)
    cards = [x for x in out if x["kind"] == "spoken_card"]
    assert len(out) == 2 and cards[0]["value"] == "3530111333300000" and check_card(cards[0]["value"])[0]


def test_listen_retries_window_with_bad_json(api, make_client, tmp_path):
    import numpy as np
    import wave
    sr = 16000
    rng = np.random.default_rng(1)
    x = (rng.normal(0, 3000, int(9 * sr))).astype(np.int16)
    wav = tmp_path / "r_audio.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes(x.tobytes())
    good = {"said": "the PIN is 4 4 7 1", "findings": [{"t": 2.0, "kind": "spoken_password", "value": "4471",
                                                        "evidence": "the PIN is 4 4 7 1"}]}
    api.add("/chat/completions", body=chat_ok("not json {", prompt=100, completion=10))
    api.add("/chat/completions", body=chat_ok(json.dumps(good), prompt=100, completion=40))
    ember = make_client(lane="hotmic-test", budget="0.50")
    res = L.listen(ember, wav, tmp_path / "w", workers=1)
    assert res["complete"] and not res["failed"]
    assert res["windows"][0]["retried"] == "EmberSchemaError"
    assert res["findings"][0]["value"] == "4471"


def test_stitch_when_second_piece_starts_earlier():
    f = [{"kind": "spoken_card", "value": "3530 1113 3330", "evidence": "It's 3530 1113 3330", "start": 22.0,
          "end": 24.0, "windows": [2]},
         {"kind": "spoken_card", "value": "1113 3330 0000", "evidence": "1113 3330 0000", "start": 21.0, "end": 25.0,
          "windows": [3]}]
    out = L.stitch_numbers(f)
    assert len(out) == 1 and out[0]["value"] == "3530111333300000"


# ---- local ffmpeg path (for anyone running Hot Mic without our job queue) and the closed-loop mask ----
def test_chunker_local_plan_writes_into_work_dir(tmp_path):
    from hotmic import chunker
    src = tmp_path / "rec.mp4"
    src.write_bytes(b"0")
    work = tmp_path / "work"
    seen = []

    def fake_runner(argv, **kw):
        seen.append(argv)
        for a in argv:
            if a.startswith(str(work.resolve()) + "/"):
                Path(a).write_bytes(b"x")
        return SimpleNamespace(returncode=0, stderr="")

    chunks, wav = chunker.cut(src, 130.0, work, heavy=False, runner=fake_runner)
    assert len(seen) == 1 and seen[0][0] == "ffmpeg" and "ssh" not in seen[0] and "mini-heavy" not in " ".join(seen[0])
    assert seen[0][seen[0].index("-i") + 1] == str(src.resolve())
    assert [round(c.offset) for c in chunks] == [0, 54, 108] and wav.exists() and wav.parent == work


def test_mask_and_check_widens_until_clean(tmp_path, monkeypatch):
    from hotmic import scan as S
    runs = []

    def fake_run(argv, **kw):                                  # stands in for ffmpeg: just creates the output
        runs.append(kw.get("heavy"))
        Path(argv[-1]).write_bytes(b"x")

    monkeypatch.setattr(S.media, "run", fake_run)
    heard_rounds = iter([["7 3 9"], []])                       # round 0: digits of the PIN still heard; round 1: clean
    monkeypatch.setattr(S, "relisten", lambda ember, wav, spans, work: [
        {"span": list(spans[0]), "said": "", "values": next(heard_rounds), "usd": 0.0}])
    monkeypatch.setattr(S, "relook", lambda *a, **k: [])
    rep = {"findings": [{"kind": "spoken_pin", "start": 150.0, "end": 154.0, "value": "7391", "confirmed": True}],
           "exit": {"t": None}, "duration": 200.0, "frame": [1280, 720],
           "mask": {"actions": [], "mute": [], "blur": [], "cut_at": None}, "verdict": "hold"}
    S.mask_and_check(object(), tmp_path / "rec.mp4", rep, tmp_path, heavy=False, work=tmp_path)
    log = rep["mask_check"]["log"]
    assert rep["mask_check"]["rounds"] == 2 and rep["mask_check"]["clean_of_secrets"] is True
    assert log[0]["leaks"] == [{"finding": 0, "how": "heard"}] and log[0]["widen_s"] == {"0": 2.5}
    assert log[1]["mute"][0][0] < log[0]["mute"][0][0]           # the second mask starts earlier
    assert set(runs) == {False}                                   # every ffmpeg job ran locally


def test_scan_lane_from_env(monkeypatch):
    from hotmic import scan as S
    got = {}
    monkeypatch.setattr(S, "EmberClient", lambda **kw: got.update(kw) or "client")
    monkeypatch.setenv("HOTMIC_LANE", "ct0212-eval")
    monkeypatch.setenv("HOTMIC_LANE_BUDGET", "0.60")
    assert S.default_client() == "client" and got == {"lane": "ct0212-eval", "lane_budget_usd": "0.60"}
    monkeypatch.delenv("HOTMIC_LANE")
    monkeypatch.delenv("HOTMIC_LANE_BUDGET")
    S.default_client()
    assert got == {"lane": "hotmic", "lane_budget_usd": "0.80"}


def test_tts_cache_respeaks_an_edited_line(tmp_path, monkeypatch):
    from hotmic.corpus import build as B
    said = []

    def fake_say(argv, check):
        said.append(argv[-1])
        B.write_wav(Path(argv[argv.index("-o") + 1]), np.zeros(1600, dtype=np.float32))

    monkeypatch.setattr(B.subprocess, "run", fake_say)
    p = tmp_path / "tts_mtgA_00.wav"
    B.write_wav(p, np.zeros(800, dtype=np.float32))                 # an old cached line without a sidecar
    assert len(B.tts("Jonah is with us too.", "Samantha", p)) == 800 and said == []
    assert len(B.tts("Jonah is with us too.", "Samantha", p)) == 1600 and said == ["Jonah is with us too."]
    B.tts("Jonah is with us too.", "Samantha", p)
    assert said == ["Jonah is with us too."]


# Text rows measured on the rendered 1280x720 frames of the corpus (pixel rows with text ink), and the boxes
# the model returned for them in v10. A blur must cover every row of the secret with a margin, or half of
# each character stays readable.
MARGIN = 8


def _blur_for(kind, box):
    mp = M.plan([{"kind": kind, "start": 30.0, "end": 35.0, "box": box}], None, 80.0, 1280, 720)
    b = mp.blur[0]
    return b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]


def test_password_blur_covers_the_whole_line_demo_mtgC():
    x0, y0, x1, y1 = _blur_for("password_on_screen", [180, 380, 380, 420])
    assert y0 <= 287 - MARGIN and y1 >= 309 + MARGIN          # "password: Copper-Field-31", rows 287-309


def test_key_blur_reaches_the_value_on_the_line_below_mtgA():
    x0, y0, x1, y1 = _blur_for("key_on_screen", [70, 360, 510, 390])   # the model boxed "aws_secret_access_key ="
    assert y0 <= 287 - MARGIN and y1 >= 306 + MARGIN          # label rows 254-275 boxed, key value rows 287-306


def test_card_blur_covers_the_whole_payment_form_mtgA():
    x0, y0, x1, y1 = _blur_for("card_on_screen", [170, 450, 610, 480])
    assert y0 <= 339 - MARGIN and y1 >= 446 + MARGIN          # number rows 339-359 … expiry/CVC/name values 429-446
    assert x0 <= 217 - MARGIN and x1 >= 780 + MARGIN          # expiry field starts at x 217, the name ends at 780


def test_line_above_the_password_stays_readable_demo_mtgC():
    # demo mtgC frame m1: "user: noreply" ink rows 253-275 (letters 253-270, descenders of p/y 271-275),
    # the password "Copper-Field-31" rows 287-309; the model's box [180, 380, 380, 420] = rows 273.6-302.4
    x0, y0, x1, y1 = _blur_for("password_on_screen", [180, 380, 380, 420])
    assert y0 >= 270                                          # the letters of "noreply" are not under the blur
    assert y0 <= 287 - MARGIN and y1 >= 309 + MARGIN          # the password is, with 8 px to spare


def test_blur_grows_less_up_than_down_and_sideways_is_unchanged():
    plain = M.box_px([100, 400, 500, 440], 1280, 720)
    raw_w = (500 - 100) / 1000 * 1280
    top, bottom = 400 / 1000 * 720, 440 / 1000 * 720
    assert plain[2] <= raw_w * (1 + 2 * M.BOX_GROW) + 2
    assert top - plain[1] <= (bottom - top) * M.BOX_UP + 2
    assert plain[1] + plain[3] >= bottom + (bottom - top) * M.BOX_GROW_Y - 2


def test_key_blur_on_a_multi_line_box_leaves_the_line_below_readable_pbp():
    # pbp 1920x1080: model boxes for the two AWS key lines; key ink rows 732-749 and 763-784; region line inside the
    # model's own box; "$ npm run verify -> TOTAL 75 checks: 75 PASS, 0 FAIL" ink rows 867-896
    mp = M.plan([{"kind": "key_on_screen", "start": 125.0, "end": 131.0, "box": [55, 680, 430, 760]},
                 {"kind": "key_on_screen", "start": 125.0, "end": 131.0, "box": [55, 710, 430, 760]}],
                None, 200.0, 1920, 1080)
    bottom = max(b["y"] + b["h"] for b in mp.blur)
    top = min(b["y"] for b in mp.blur)
    assert top <= 732 - MARGIN and bottom >= 784 + MARGIN     # both key lines under the blur
    assert bottom <= 867                                      # the TOTAL line fully out of the blur
    assert bottom >= 784 + 40                                 # the key's value: at least 40 px of margin below


def test_text_below_only_for_a_one_line_box():
    one = _blur_for("key_on_screen", [100, 400, 500, 430])        # 3 % of the frame: one line
    multi = _blur_for("key_on_screen", [100, 400, 500, 480])      # 8 %: several lines
    pw = _blur_for("password_on_screen", [100, 400, 500, 480])    # a password box keeps the margin from its height
    h1, h8 = 0.03 * 720, 0.08 * 720
    assert one[3] >= 430 / 1000 * 720 + h1 * (M.BOX_GROW_Y + M.TEXT_BELOW) - 2
    assert multi[3] <= 480 / 1000 * 720 + M.LINE_H / 1000 * 720 * M.BOX_GROW_Y + 2   # down margin from one line
    assert pw[3] >= 480 / 1000 * 720 + h8 * M.BOX_GROW_Y - 2


def test_card_blur_is_not_cut_by_the_one_line_down_margin():
    box = [550, 300, 950, 400]                                   # 10 % of the frame: the margin from one line must not apply
    x, y, w, h = M.box_px(box, 1280, 720, below=M.CARD_BELOW, below_min=M.CARD_BELOW_MIN)
    assert _blur_for("card_on_screen", box)[3] == y + h
