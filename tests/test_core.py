import json
import os
import subprocess
import sys
import threading
import time
from decimal import Decimal
from pathlib import Path

import pytest

from conftest import FAKE_KEY, chat_ok, read_jsonl
from ember_core import BudgetExceeded, EmberEstimateError, EmberHTTPError, EmberSchemaError, TransportError
from ember_core import media, parts as P
from ember_core.client import redact
from ember_core.ledger import Ledger
from ember_core.pricing import cost_tokens, cost_usage, normalize_usage

REPO = Path(__file__).resolve().parents[1]


# ---------- pricing -------------------------------------------------------
def test_pricing_matches_gate_probe():
    # probe 2026-11-29: two calls, 454/600 and 454/283 tokens, reported $0.000532
    a = cost_usage({"prompt_tokens": 454, "completion_tokens": 600, "prompt_tokens_details": {"cached_tokens": 0}})
    b = cost_usage({"prompt_tokens": 454, "completion_tokens": 283})
    assert a == Decimal("0.0003454") and b == Decimal("0.0001869")
    assert (a + b).quantize(Decimal("0.000001")) == Decimal("0.000532")


def test_cached_tokens_billed_at_cached_rate():
    # 1792 of 1847 input cached (doc example): 55*0.10 + 1792*0.004 + 98*0.50 per 1M
    usd = cost_usage({"input_tokens": 1847, "output_tokens": 98, "input_tokens_details": {"cached_tokens": 1792}})
    assert usd == Decimal("0.000061668")


def test_long_context_tier_billed_in_full():
    assert cost_tokens(200_000, 0) == Decimal("0.02")
    assert cost_tokens(200_001, 0) == Decimal("0.0600003")  # all tokens at $0.30/1M
    assert cost_tokens(300_000, 1000) == Decimal("0.0915")


def test_normalize_both_usage_shapes():
    assert normalize_usage({"input_tokens": 10, "output_tokens": 3,
                            "output_tokens_details": {"reasoning_tokens": 2}}) == \
        {"input": 10, "cached": 0, "output": 3, "reasoning": 2}
    assert normalize_usage({"prompt_tokens": 7, "completion_tokens": 1})["input"] == 7


# ---------- client happy path + ledger -----------------------------------
def test_chat_logs_spend_and_trace(api, make_client, dirs):
    api.add("/chat/completions", body=chat_ok("hello", prompt=454, completion=283))
    c = make_client()
    r = c.chat(["Say hello"], tag="item-1")
    assert r.text == "hello" and r.usd == pytest.approx(0.0001869)
    body = api.calls[-1]["body"]
    assert body["reasoning_effort"] == "minimal" and body["max_tokens"] == 4000 and body["model"] == "muse-ember-1.0"
    s = read_jsonl(dirs[0] / "test.jsonl")
    t = read_jsonl(dirs[1] / "test.jsonl")
    assert len(s) == 1 and len(t) == 1
    assert s[0]["usd"] == 0.0001869 and s[0]["billed"] == "yes" and s[0]["tag"] == "item-1"
    assert s[0]["usage"]["prompt_tokens"] == 454 and s[0]["ts"].endswith("Z")
    assert "request" not in s[0] and t[0]["request"][0]["content"][0]["text"] == "Say hello"
    assert not list((dirs[0] / ".pending").glob("*.json"))


def test_text_only_uses_heuristic_without_count_call(api, make_client, dirs):
    api.add("/chat/completions", body=chat_ok())
    make_client().chat(["short prompt"])
    assert api.paths() == ["/chat/completions"]
    assert read_jsonl(dirs[0] / "test.jsonl")[0]["est_method"] == "text heuristic"


def test_audio_estimate_from_duration_plus_counted_text(api, make_client, dirs, tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF" + b"\0" * 2000)
    api.add("/responses/input_tokens", body={"object": "response.input_tokens", "input_tokens": 166})
    api.add("/chat/completions", body=chat_ok(prompt=454, completion=100))
    c = make_client(duration_probe=lambda path: 33.8)
    c.chat(["Transcribe.", P.audio(wav)], max_tokens=2000)
    assert api.paths() == ["/responses/input_tokens", "/chat/completions"]
    # the count request carries only the text part (the server does not count media anyway)
    assert [x["type"] for x in api.calls[0]["body"]["input"][0]["content"]] == ["input_text"]
    rec = read_jsonl(dirs[0] / "test.jsonl")[0]
    # text 166×1.2 → 200, audio 33.8 s × 9 tok/s × 1.5 → 457
    assert rec["est_input_tokens"] == 200 + 457 and "audio 33.8s" in rec["est_method"]
    assert rec["est_input_tokens"] >= rec["usage"]["prompt_tokens"]
    # (3) the reservation includes the full output budget
    assert rec["est_usd_max"] == float(cost_tokens(657, 2000))
    t = read_jsonl(dirs[1] / "test.jsonl")[0]
    assert t["request"][0]["content"][1]["type"] == "audio" and "data" not in json.dumps(t["request"])
    assert "path" not in json.dumps(t["request"])


def test_regression_60s_video_reserves_at_least_20k_tokens(api, make_client, dirs, tmp_path):
    mp4 = tmp_path / "v.mp4"
    mp4.write_bytes(b"0" * 100)
    api.add("/responses/input_tokens", body={"input_tokens": 215})  # what the free count really said
    api.add("/chat/completions", body=chat_ok(prompt=15892, completion=300))
    c = make_client(duration_probe=lambda path: 60.1)
    c.chat(["What happens in this clip?", P.video(mp4)], max_tokens=1000)
    rec = read_jsonl(dirs[0] / "test.jsonl")[0]
    assert rec["est_input_tokens"] >= 20_000 and rec["est_input_tokens"] >= rec["usage"]["prompt_tokens"]
    assert "video 60.1s" in rec["est_method"]


def test_parallel_long_videos_cannot_break_the_lane_budget(api, make_client, dirs, tmp_path):
    mp4 = tmp_path / "v.mp4"
    mp4.write_bytes(b"0" * 100)
    api.delay = 0.05
    api.add("/responses/input_tokens", body={"input_tokens": 20})
    api.add("/chat/completions", body=chat_ok(prompt=37_000, completion=1000))  # a 143 s clip, ~259 tok/s
    c = make_client(budget="0.013", duration_probe=lambda path: 143.0)
    # each reserve: (24 + 56,843) × $0.10/1M + 1000 × $0.50/1M ≈ $0.00619 → two fit in $0.013
    ok, refused = [], []

    def go():
        try:
            ok.append(c.chat(["q", P.video(mp4)], max_tokens=1000))
        except BudgetExceeded:
            refused.append(1)

    th = [threading.Thread(target=go) for _ in range(6)]
    [t.start() for t in th]
    [t.join() for t in th]
    spent = sum(r["usd"] for r in read_jsonl(dirs[0] / "test.jsonl"))
    assert len(ok) == 2 and len(refused) == 4 and spent <= 0.013


def test_no_ffprobe_refuses_instead_of_zero_estimate(api, make_client, dirs, tmp_path, monkeypatch):
    from ember_core import client as C
    mp4 = tmp_path / "v.mp4"
    mp4.write_bytes(b"0" * 100)
    monkeypatch.setattr(C.shutil, "which", lambda name: None)
    api.add("/chat/completions", body=chat_ok())
    c = make_client(duration_probe=C.ffprobe_duration)  # the real probe function, with ffprobe "missing"
    with pytest.raises(EmberEstimateError):
        c.chat(["x", P.video(mp4)])
    assert api.calls == [] and not (dirs[0] / "test.jsonl").exists()
    assert not list((dirs[0] / ".pending").glob("*.json"))


def test_remote_media_needs_duration_and_pdf_defaults(api, make_client, dirs, tmp_path):
    api.add("/responses/input_tokens", body={"input_tokens": 10})
    api.add("/responses", body={"status": "completed", "output": [], "usage": {"input_tokens": 5, "output_tokens": 1}})
    api.add("/chat/completions", body=chat_ok())  # image/pdf inline go through Chat Completions
    c = make_client(budget="1.00")
    with pytest.raises(EmberEstimateError):
        c.ask(["x", P.video(file_id="file-v")])
    assert all(x["path"] != "/responses" for x in api.calls)
    c.ask(["x", P.video(file_id="file-v", duration_s=10)])
    c.ask(["x", P.image(url="https://example.com/a.png")])
    pdf = tmp_path / "d.pdf"
    pdf.write_bytes(b"%PDF-1.4 <</Type /Pages>> <</Type /Page>> <</Type /Page>> %%EOF")
    c.ask(["x", P.pdf(pdf)])
    c.ask(["x", P.pdf(file_id="file-p")])
    est = [r["est_input_tokens"] for r in read_jsonl(dirs[0] / "test.jsonl")]
    assert est == [12 + 3975, 12 + 4500, 12 + 6600, 12 + 330_000]  # 10 s video, image of unknown size, unknown pdf → 100 p


# ---------- hard stop ----------------------------------------------------
def test_global_stop_refuses_before_any_request(api, make_client, dirs):
    dirs[0].mkdir(parents=True)
    (dirs[0] / "other.jsonl").write_text(json.dumps({"lane": "other", "usd": 7.999}) + "\n")
    api.add("/chat/completions", body=chat_ok())
    c = make_client(budget="1.00")
    with pytest.raises(BudgetExceeded) as e:
        c.chat(["x"], max_tokens=4000)  # worst case ≈ $0.00203 > $0.001 left
    assert e.value.scope == "global" and api.calls == []
    assert not (dirs[0] / "test.jsonl").exists()


def test_lane_stop_refuses_when_lane_budget_would_be_exceeded(api, make_client, dirs):
    api.add("/chat/completions", body=chat_ok(prompt=100, completion=20))
    c = make_client(budget="0.00204")
    c.chat(["first"], max_tokens=4000)  # reserves ≤$0.00203, spends $0.00002
    with pytest.raises(BudgetExceeded) as e:
        c.chat(["second"], max_tokens=4000)
    assert e.value.scope == "lane" and len(api.calls) == 1


def test_global_cap_cannot_be_raised_above_8(dirs):
    led = Ledger(dirs[0], dirs[1], "x", "100", global_cap_usd="50")
    assert led.global_cap == Decimal("8.00")


def test_parallel_calls_never_exceed_budget(api, make_client, dirs):
    api.delay = 0.05
    api.add("/chat/completions", body=chat_ok(prompt=10, completion=4000, reasoning=0))  # spends the full worst case
    c = make_client(budget="0.0105")  # each call worst case $0.0020 + heuristic input → 5 fit, the 6th must not
    ok, refused = [], []

    def go(i):
        try:
            ok.append(c.chat([f"q{i}"], max_tokens=4000))
        except BudgetExceeded:
            refused.append(i)

    th = [threading.Thread(target=go, args=(i,)) for i in range(12)]
    [t.start() for t in th]
    [t.join() for t in th]
    spent = sum(r["usd"] for r in read_jsonl(dirs[0] / "test.jsonl"))
    assert spent <= 0.0105 and len(ok) == 5 and len(refused) == 7


def test_stale_reservation_of_dead_process_is_ignored(dirs):
    led = Ledger(dirs[0], dirs[1], "x", "0.01")
    (dirs[0] / ".pending" / "dead.json").write_text(json.dumps({"lane": "x", "usd": 0.009, "pid": 999999, "t": time.time()}))
    led.reserve(Decimal("0.005"))  # would fail if the dead reservation counted
    assert not (dirs[0] / ".pending" / "dead.json").exists()


# ---------- retries ------------------------------------------------------
def test_429_retries_honour_retry_after_and_are_not_billed(api, make_client, dirs):
    api.add("/chat/completions", 429, {"error": {"type": "rate_limit_error"}}, {"retry-after": "7"})
    api.add("/chat/completions", body=chat_ok())
    c = make_client()
    r = c.chat(["x"])
    assert r.text == "ok" and c.sleeps and c.sleeps[0] >= 7
    recs = read_jsonl(dirs[0] / "test.jsonl")
    assert [x["status"] for x in recs] == [429, 200] and recs[0]["usd"] == 0 and recs[0]["billed"] == "no"


def test_503_then_success(api, make_client, dirs):
    api.add("/chat/completions", 503, {"error": {"code": "service_overloaded"}})
    api.add("/chat/completions", body=chat_ok())
    assert make_client().chat(["x"]).text == "ok"
    assert [x["status"] for x in read_jsonl(dirs[0] / "test.jsonl")] == [503, 200]


def test_500_counted_as_worst_case_then_retried(api, make_client, dirs):
    api.add("/chat/completions", 500, {"error": {"type": "server_error"}})
    api.add("/chat/completions", body=chat_ok())
    make_client().chat(["x"], max_tokens=1000)
    recs = read_jsonl(dirs[0] / "test.jsonl")
    assert recs[0]["billed"] == "unknown" and recs[0]["usd"] == recs[0]["est_usd_max"] > 0
    assert recs[1]["billed"] == "yes"


def test_504_is_not_retried(api, make_client, dirs):
    api.add("/chat/completions", 504, {"error": {"code": "gateway_timeout"}})
    with pytest.raises(EmberHTTPError) as e:
        make_client().chat(["x"])
    assert e.value.status == 504 and len(api.calls) == 1
    assert read_jsonl(dirs[0] / "test.jsonl")[0]["billed"] == "unknown"


def test_400_raises_without_retry_and_releases_reservation(api, make_client, dirs):
    api.add("/chat/completions", 400, {"error": {"message": "`top_p` bad", "type": "invalid_request_error"}})
    with pytest.raises(EmberHTTPError):
        make_client().chat(["x"])
    assert len(api.calls) == 1
    assert read_jsonl(dirs[0] / "test.jsonl")[0]["usd"] == 0
    assert not list((dirs[0] / ".pending").glob("*.json"))


def test_transport_timeout_counted_and_retried(api, make_client, dirs):
    api.add("/chat/completions", exc=TransportError("TimeoutError: timed out"))
    api.add("/chat/completions", body=chat_ok())
    assert make_client().chat(["x"]).text == "ok"
    recs = read_jsonl(dirs[0] / "test.jsonl")
    assert recs[0]["status"] == "transport_error" and recs[0]["billed"] == "unknown" and recs[0]["usd"] > 0


# ---------- structured output / responses ------------------------------
def test_json_schema_chat(api, make_client):
    api.add("/chat/completions", body=chat_ok('{"label": "billing"}'))
    schema = {"type": "object", "properties": {"label": {"type": "string"}}, "required": ["label"]}
    r = make_client().chat(["classify"], schema=schema, schema_name="ticket")
    assert r.data == {"label": "billing"}
    rf = api.calls[-1]["body"]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["name"] == "ticket"


def test_truncated_reasoning_gives_clear_schema_error(api, make_client):
    api.add("/chat/completions", body=chat_ok(None, completion=600, reasoning=598, finish="length"))
    with pytest.raises(EmberSchemaError) as e:
        make_client().chat(["x"], schema={"type": "object"}, max_tokens=600)
    assert "output budget" in str(e.value) and e.value.result.truncated


def test_responses_endpoint_shape_and_extraction(api, make_client, dirs):
    api.add("/responses/input_tokens", body={"input_tokens": 50})
    api.add("/responses", body={"status": "completed", "output": [
        {"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": '{"a": 1}'}]}],
        "usage": {"input_tokens": 60, "output_tokens": 10, "input_tokens_details": {"cached_tokens": 0}}})
    c = make_client(prompt_cache_key="core-tests")
    r = c.ask([P.pdf(file_id="file-abc"), "Summarize"], system="Be brief", schema={"type": "object"})
    body = api.calls[-1]["body"]
    assert api.calls[-1]["path"] == "/responses" and body["store"] is False
    assert body["reasoning"] == {"effort": "minimal"} and body["text"]["format"]["type"] == "json_schema"
    assert body["instructions"] == "Be brief" and body["prompt_cache_key"] == "core-tests"
    assert body["input"][0]["content"][0] == {"type": "input_file", "file_id": "file-abc"}
    assert r.data == {"a": 1} and r.finish_reason == "completed"
    assert read_jsonl(dirs[0] / "test.jsonl")[0]["usd"] == float(cost_tokens(60, 10))


def test_part_rendering_both_endpoints(tmp_path):
    img = tmp_path / "x.png"
    img.write_bytes(b"\x89PNG" + b"0" * 10)
    mp4 = tmp_path / "v.mp4"
    mp4.write_bytes(b"0" * 10)
    assert P.image(img).chat()["image_url"]["url"].startswith("data:image/png;base64,")
    assert P.image(img).responses()["image_url"].startswith("data:image/png;base64,")
    assert P.video(mp4, fps=1).chat() == {"type": "video_url", "video_url": {"url": P.video(mp4).chat()["video_url"]["url"], "fps": 1}}
    assert P.video(file_id="file-v").responses() == {"type": "input_video", "file_id": "file-v"}
    assert P.audio(file_id="file-a").responses() == {"type": "input_audio", "file_id": "file-a"}
    with pytest.raises(ValueError):
        P.audio(tmp_path / "x.ogg")


# ---------- secrets ------------------------------------------------------
def test_key_never_in_repr_logs_or_trace(api, make_client, dirs):
    api.add("/chat/completions", body=chat_ok())
    c = make_client(trace_content="full")
    c.chat([f"my api_key = {FAKE_KEY} and card 4111 1111 1111 1111"])
    assert FAKE_KEY not in repr(c)
    for d in dirs:
        blob = (d / "test.jsonl").read_text()
        assert FAKE_KEY not in blob and "4111 1111" not in blob
    assert api.calls[0]["headers"]["Authorization"] == f"Bearer {FAKE_KEY}"
    assert redact("Bearer abcdefghijklmnop") == "Bearer [REDACTED]"


# ---------- recount ------------------------------------------------------
def _run_recount(*args):
    return subprocess.run([sys.executable, str(REPO / "scripts" / "recount.py"), *args],
                          capture_output=True, text=True)


def test_recount_equals_ledger_sum_to_the_cent(api, make_client, dirs):
    api.add("/chat/completions", 500, {})
    api.add("/chat/completions", body=chat_ok(prompt=1234, completion=567, cached=1000))
    c = make_client()
    for i in range(7):
        c.chat([f"q{i}"], max_tokens=800)
    p = _run_recount(str(dirs[0]), "--json")
    out = json.loads(p.stdout)
    assert p.returncode == 0 and out["ok"] and out["mismatches"] == []
    logged = sum(Decimal(str(r["usd"])) for r in read_jsonl(dirs[0] / "test.jsonl"))
    assert Decimal(out["upper_bound"]) == logged  # confirmed + unknown worst case == every logged $
    assert Decimal(out["confirmed"]) == 7 * cost_usage(chat_ok(prompt=1234, completion=567, cached=1000)["usage"])
    assert c.spend()["spent_lane"] == float(logged)
    assert out["tokens"] == {"calls": 7, "input": 7 * 1234, "cached": 7000, "output": 7 * 567, "reasoning": 35}
    assert "input 8,638 · output 3,969 · cached 7,000" in _run_recount(str(dirs[0])).stdout
    p2 = _run_recount(str(dirs[0]), "--usage-usd", str(Decimal(out["confirmed"]).quantize(Decimal("0.01"))))
    assert p2.returncode == 0 and "MATCH" in p2.stdout


def test_recount_detects_tampered_line(api, make_client, dirs):
    api.add("/chat/completions", body=chat_ok())
    make_client().chat(["x"])
    f = dirs[0] / "test.jsonl"
    rec = read_jsonl(f)[0]
    rec["usd"] = 0.0
    f.write_text(json.dumps(rec) + "\n")
    p = _run_recount(str(dirs[0]))
    assert p.returncode == 1 and "FAIL" in p.stdout


# ---------- media --------------------------------------------------------
def test_media_commands_and_heavy_wrapping():
    assert media.cut_around_cmd("a.mp4", "b.mp4", 5, 10)[5:10] == ["-ss", "0.000", "-i", "a.mp4", "-t"]
    assert media.extract_audio_cmd("a.mp4", "a.mp3")[-4:] == ["libmp3lame", "-b:a", "32k", "a.mp3"]
    m = media.mute_cmd("a.mp4", "b.mp4", [(1, 2), (5.5, 6)])
    assert "volume=enable='between(t,1.000,2.000)+between(t,5.500,6.000)':volume=0" in m and "copy" in m
    b = media.blur_cmd("a.mp4", "b.mp4", 10, 20, 100, 50, start=1, end=3)
    assert "[0:v]split[m][c];[c]crop=100:50:10:20,boxblur=20:2:11:2[b];[m][b]overlay=10:20:enable='between(t,1.000,3.000)'[v]" in b


# ---------- media on the mini (fake ssh / rsync / mini-heavy only) --------
class FakeRunner:
    def __init__(self, fail_on=None):
        self.calls, self.fail_on = [], fail_on

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        rc = 1 if self.fail_on and self.fail_on(argv) else 0
        return subprocess.CompletedProcess(argv, rc, "", "boom" if rc else "")


def test_heavy_run_copies_inputs_runs_in_remote_dir_and_copies_back(tmp_path):
    src = tmp_path / "my clip.mp4"
    src.write_bytes(b"0")
    fake = FakeRunner()
    media.run(media.extract_audio_cmd(src, tmp_path / "out" / "a.wav"), lane="CT2911-EMBER-HOTMIC", runner=fake)
    rd = f"{media.REMOTE_LANES}/2026-11-29-ember-ct2911-ember-hotmic"
    assert fake.calls[0] == ["ssh", "mini", f"mkdir -p {rd}/in {rd}/out"]
    assert fake.calls[1] == ["rsync", "-a", str(src.resolve()), f"mini:{rd}/in/in0_my_clip.mp4"]
    job = fake.calls[2]
    assert job[:2] == ["mini-heavy", media.PROJECT_DIR.name] and job[job.index("--cwd") + 1] == rd
    assert "--no-sync-wait" in job and job[-1].startswith("ffmpeg ") and "-i in/in0_my_clip.mp4" in job[-1]
    assert job[job.index("--mem-gb") + 1] == "1"                     # default memory estimate for the queue gate
    fake2 = FakeRunner()
    media.run(media.extract_audio_cmd(src, tmp_path / "out" / "a.wav"), lane="CT2911-EMBER-HOTMIC", runner=fake2,
              mem_gb=3.5)
    assert fake2.calls[2][fake2.calls[2].index("--mem-gb") + 1] == "3.5"
    assert job[-1].endswith(" out/a.wav") and str(tmp_path) not in job[-1]
    assert fake.calls[3] == ["rsync", "-a", f"mini:{rd}/out/a.wav", str(tmp_path / "out" / "a.wav")]
    assert len(fake.calls) == 4 and not any("rm" in " ".join(c).split() for c in fake.calls)


def test_heavy_run_stops_at_first_failure(tmp_path):
    src = tmp_path / "a.mp4"
    src.write_bytes(b"0")
    fake = FakeRunner(fail_on=lambda argv: argv[0] == "mini-heavy")
    with pytest.raises(subprocess.CalledProcessError):
        media.run(media.cut_cmd(src, tmp_path / "b.mp4", 1, 2), lane="m96", runner=fake)
    assert [c[0] for c in fake.calls] == ["ssh", "rsync", "mini-heavy"]  # no copy-back after a failed job


def test_heavy_run_refuses_logs_keys_and_bad_remote_dirs(tmp_path):
    bad = tmp_path / "spend" / "x.mp4"
    bad.parent.mkdir()
    bad.write_bytes(b"0")
    fake = FakeRunner()
    with pytest.raises(ValueError):
        media.run(media.extract_audio_cmd(bad, tmp_path / "a.wav"), lane="m96", runner=fake)
    for rd in ["/", media.REMOTE_LANES, media.REMOTE_LANES + "/", media.REMOTE_LANES + "/../x", "/tmp/x",
               media.REMOTE_LANES + "/a/b", media.REMOTE_LANES + "/a b", media.REMOTE_LANES + "/$HOME",
               media.REMOTE_LANES + "/..", media.REMOTE_LANES + "/-rf"]:
        with pytest.raises(ValueError):
            media.run(media.extract_audio_cmd(tmp_path / "a.mp4", tmp_path / "a.wav"), lane="m96",
                      remote_dir=rd, runner=fake)
        with pytest.raises(ValueError):
            media.cleanup_remote(rd, runner=fake)
    assert fake.calls == []


def test_cleanup_remote_removes_only_the_lane_folder():
    fake = FakeRunner()
    media.cleanup_remote(lane="M96", runner=fake)
    assert fake.calls == [["ssh", "mini", f"rm -rf -- {media.REMOTE_LANES}/2026-11-29-ember-m96"]]
    with pytest.raises(ValueError):  # under ~/lanes/ but not one of ours
        media.cleanup_remote(media.REMOTE_LANES + "/other-project", runner=fake)
    assert len(fake.calls) == 1


def test_light_run_stays_local():
    fake = FakeRunner()
    media.run(["ffmpeg", "-version"], lane="core", heavy=False, runner=fake)
    assert fake.calls == [["ffmpeg", "-version"]]


# ---- image estimate by pixels (regression on the 9 paid HOTMIC relook calls, spend/hotmic.jsonl 2026-11-29) ----
# (ts, width, height, billed prompt_tokens); every call carried the same 288-char prompt whose
# server count ×1.2 was 269 tokens (journal est 2,669 = 269 + old flat image 1,600 ×1.5).
RELOOK_CALLS = [
    ("2026-11-29T04:32:54.643Z", 1920, 1080, 2763), ("2026-11-29T04:32:56.341Z", 1920, 1080, 2763),
    ("2026-11-29T04:36:02.949Z", 1280, 720, 1268), ("2026-11-29T04:36:05.742Z", 1280, 720, 1268),
    ("2026-11-29T04:36:07.782Z", 1280, 720, 1268), ("2026-11-29T04:37:37.346Z", 1920, 1080, 2763),
    ("2026-11-29T04:37:39.144Z", 1920, 1080, 2763), ("2026-11-29T04:39:13.454Z", 1280, 720, 1268),
    ("2026-11-29T04:39:16.057Z", 1280, 720, 1268),
]
RELOOK_TEXT_EST = 269


def _jpeg_header(w, h):
    sof = b"\xff\xc0" + (17).to_bytes(2, "big") + b"\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x03" + b"\0" * 9
    app0 = b"\xff\xe0" + (16).to_bytes(2, "big") + b"JFIF\0" + b"\0" * 9
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


def test_image_estimate_covers_every_paid_relook_call():
    from ember_core.client import MEDIA_SAFETY, image_tokens
    old_misses = 0
    for ts, w, h, billed in RELOOK_CALLS:
        n, note = image_tokens(w, h)
        est = RELOOK_TEXT_EST + -(-n * MEDIA_SAFETY // 1)
        assert est >= billed, (ts, est, billed)
        assert note == f"image {w}x{h}"
        old_misses += (RELOOK_TEXT_EST + 2400) < billed
    assert old_misses == 4  # the flat 1,600 default under-estimated 4 of 9 (all the 1080p frames)
    # unknown size falls back to a 1080p-sized default, never below the biggest frame billed so far
    assert image_tokens(None, None)[0] * MEDIA_SAFETY + RELOOK_TEXT_EST >= 2763


def test_image_size_reader(tmp_path):
    png = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (1280).to_bytes(4, "big") + (720).to_bytes(4, "big") + b"\0" * 20
    assert P.image_size(png) == (1280, 720)
    assert P.image_size(_jpeg_header(1920, 1080)) == (1920, 1080)
    assert P.image_size(b"GIF89a" + (640).to_bytes(2, "little") + (480).to_bytes(2, "little")) == (640, 480)
    assert P.image_size(b"not an image at all") is None


def test_image_call_reserves_by_pixels(api, make_client, dirs, tmp_path):
    jpg = tmp_path / "frame.jpg"
    jpg.write_bytes(_jpeg_header(1920, 1080))
    api.add("/responses/input_tokens", body={"input_tokens": 224})
    api.add("/chat/completions", body=chat_ok(prompt=2763, completion=60))
    c = make_client()
    c.chat(["List readable secrets.", P.image(jpg)], max_tokens=600)
    rec = read_jsonl(dirs[0] / "test.jsonl")[0]
    assert "image 1920x1080" in rec["est_method"]
    assert rec["est_input_tokens"] >= rec["usage"]["prompt_tokens"] == 2763
    t = read_jsonl(dirs[1] / "test.jsonl")[0]
    assert t["request"][0]["content"][1]["width"] == 1920
