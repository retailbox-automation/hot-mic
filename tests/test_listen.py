"""ember_core.listen — windows, pure-Python wav slicing, merge, and the parallel listen loop (fake API)."""
import json
import random
import wave
from array import array

from conftest import chat_ok, read_jsonl
from ember_core import listen as L

SCHEMA = {"type": "object", "properties": {"said": {"type": "string"}, "findings": {"type": "array", "items": {
    "type": "object", "properties": {"t": {"type": "number"}, "kind": {"type": "string"}, "value": {"type": "string"},
                                     "evidence": {"type": "string"}}, "required": ["t", "kind", "value", "evidence"]}}},
          "required": ["said", "findings"]}
INSTR = "Listen to this short clip; report any secret said aloud with t = seconds from the start of THIS clip."


def make_wav(path, seconds, sr=16000, loud_from=0.0, loud_to=None, seed=0):
    rnd = random.Random(seed)
    n = int(seconds * sr)
    lo, hi = int(loud_from * sr), int((loud_to if loud_to is not None else seconds) * sr)
    x = array("h", (int(max(-32767, min(32767, rnd.gauss(0, 3000)))) if lo <= i < hi else 0 for i in range(n)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(x.tobytes())
    return path


def found(*items, said="..."):
    return chat_ok(json.dumps({"said": said, "findings": list(items)}), prompt=180, completion=60)


# ---- moved from HOTMIC (744c300 tests/test_hotmic.py) -------------------------------------------------
def test_windows_cover_with_overlap():
    w = L.windows(30.0, 10, 7)
    assert w[0] == (0.0, 10.0) and w[1] == (7.0, 17.0) and w[-1][1] == 30.0
    assert all(b - a <= 10 for a, b in w)
    # every instant except the first/last 1.5 s sits ≥1.5 s inside some window (no phrase lost on an edge)
    for t10 in range(15, 285):
        t = t10 / 10
        assert any(a + 1.5 <= t <= b - 1.5 for a, b in w), t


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
    wav = make_wav(tmp_path / "rec_audio.wav", 24, loud_from=14)          # first 14 s silent
    api.add("/responses/input_tokens", body={"input_tokens": 166})
    api.add("/chat/completions", body=found({"t": 3.0, "kind": "spoken_password", "value": "739158",
                                             "evidence": "the PIN is 739158"}))
    ember = make_client(lane="listen-test", budget="0.50")
    res = L.listen(ember, wav, tmp_path / "w", schema=SCHEMA, instructions=INSTR, workers=1)
    skipped = [w for w in res["windows"] if w.get("skipped")]
    assert [(w["a"], w["b"]) for w in skipped] == [(0.0, 10.0)]           # only the fully silent window
    called = [w for w in res["windows"] if "call_id" in w]
    assert [w["a"] for w in called] == [7.0, 14.0]
    f = res["findings"]
    assert len(f) == 1 and f[0]["start"] == 10.0 and f[0]["windows"] == [1, 2]   # 7 + 3, merged with 14 + 3
    assert res["usd"] > 0 and res["complete"]
    assert ember.probed == []                      # window length is known: no ffprobe per window
    body = api.calls[-1]["body"]
    assert body["messages"][0]["content"][0]["text"] == INSTR and body["response_format"]["type"] == "json_schema"
    assert not (tmp_path / "w" / "rec_audio_w000_0-10.wav").exists()     # silent window is not even written


# ---- new ------------------------------------------------------------------------------------------------
def test_finding_on_a_window_edge_is_not_lost(api, make_client, tmp_path):
    """A password said at 9-11 s straddles windows 0-10 and 7-17: the first hears only the start of it,
    the second hears it whole. The merged result keeps the full value and the earliest start."""
    wav = make_wav(tmp_path / "edge.wav", 20)
    api.add("/responses/input_tokens", body={"input_tokens": 166})
    api.add("/chat/completions", body=found({"t": 9.2, "kind": "spoken_password", "value": "Maple",
                                             "evidence": "the password is Maple"}))
    api.add("/chat/completions", body=found({"t": 2.4, "kind": "spoken_password", "value": "Maple Rocket 19",
                                             "evidence": "the password is Maple Rocket nineteen"}))
    api.add("/chat/completions", body=found())
    res = L.listen(make_client(budget="0.50"), wav, tmp_path / "w", schema=SCHEMA, instructions=INSTR, workers=1)
    f = res["findings"]
    assert len(f) == 1 and f[0]["value"] == "Maple Rocket 19" and f[0]["windows"] == [0, 1]
    assert f[0]["start"] == 9.2 and 9.0 <= f[0]["start"] <= 11.0


def test_parallel_windows_never_break_the_budget(api, make_client, dirs, tmp_path):
    wav = make_wav(tmp_path / "long.wav", 120)   # 17 windows
    api.delay = 0.03
    api.add("/responses/input_tokens", body={"input_tokens": 166})
    api.add("/chat/completions", body=chat_ok(json.dumps({"said": "x", "findings": []}), prompt=300, completion=900,
                                              reasoning=0))
    # each window reserves (166×1.2 → 200 text + 10 s × 9 × 1.5 = 135) × $0.1/1M + 900 × $0.5/1M = $0.0004835
    ember = make_client(lane="listen-budget", budget="0.0025")
    res = L.listen(ember, wav, tmp_path / "w", schema=SCHEMA, instructions=INSTR, workers=8)
    spent = sum(r["usd"] for r in read_jsonl(dirs[0] / "listen-budget.jsonl"))
    ok = [w for w in res["windows"] if "call_id" in w]
    assert spent <= 0.0025 and 1 <= len(ok) <= 5
    assert not res["complete"] and {x["why"] for x in res["failed"]} == {"budget"}
    assert len(ok) + len(res["failed"]) == len(L.windows(120.0))


def test_custom_parse_and_pcm_roundtrip(api, make_client, tmp_path):
    wav = make_wav(tmp_path / "a.wav", 5, seed=3)
    pcm, sr = L.read_pcm(wav)
    assert sr == 16000 and len(pcm) == 5 * 16000
    level = L.write_window(pcm, sr, 1.0, 3.0, tmp_path / "cut.wav")
    back, _ = L.read_pcm(tmp_path / "cut.wav")
    assert list(back) == list(pcm[16000:48000]) and 0.05 < level < 0.15   # gauss σ=3000 → RMS ≈ 0.092
    api.add("/chat/completions", body=found(said="hello"))
    api.add("/responses/input_tokens", body={"input_tokens": 166})
    res = L.listen(make_client(budget="0.50"), wav, tmp_path / "w", schema=SCHEMA, instructions=INSTR,
                   parse=lambda d, a, b, k: [{"kind": "said", "value": d["said"], "start": a, "end": b,
                                              "windows": [k]}])
    assert res["findings"][0]["value"] == "hello" and res["findings"][0]["start"] == 0.0
