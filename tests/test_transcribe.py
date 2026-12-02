"""Offline tests for the transcript (hotmic/transcribe.py) and its measurement (hotmic/transcript_eval.py):
Ember is replaced, no network, no ffmpeg."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from hotmic import __main__ as CLI
from hotmic import transcribe as TR
from hotmic import transcript_eval as EV
from test_app import sample_report

ORIG_ROWS = [  # report["transcript"]: rough text of the ORIGINAL, incl. muted talk
    {"t": 28.0, "said": "Okay the admin password for this box is spelled K 9 Z Q 7 do not write it down"},
    {"t": 46.0, "said": "Between us their budget is forty thousand but they will go higher if we push"},
]
CLEAN_LINES = [
    {"start": 0.5, "end": 4.0, "speaker": "Ines Calder", "text": "Thanks for joining, Hana."},
    {"start": 5.0, "end": 9.0, "speaker": "Hana Morita", "text": "Happy to be here, let's look at the payout screens."},
    {"start": 10.0, "end": 14.0, "speaker": "Tobias Wren", "text": "This is the roadmap for the first quarter."},
]


def report():
    rep = sample_report()
    rep["transcript"] = [dict(r) for r in ORIG_ROWS]
    rep["exit"]["timeline"] = [{"t": 0.0, "event": "present", "name": "ines calder", "external": False},
                               {"t": 0.0, "event": "present", "name": "tobias wren", "external": False},
                               {"t": 0.0, "event": "present", "name": "hana morita", "external": True},
                               {"t": 19.0, "event": "left", "name": "hana morita", "external": True},
                               {"t": 25.0, "event": "joined", "name": "hana morita", "external": True},
                               {"t": 45.0, "event": "left", "name": "hana morita", "external": True}]
    return rep


class FakeEmber:
    model = "muse-ember-1.0"

    def __init__(self, segments_per_call):
        self.script, self.calls = list(segments_per_call), []

    def chat(self, parts, **kw):
        self.calls.append({"parts": parts, **kw})
        segs = self.script.pop(0) if self.script else []
        return SimpleNamespace(data={"segments": segs}, usd=0.001, call_id=f"call-{len(self.calls)}")


def run(segs, tmp_path, rep=None, approach="whole"):
    rep = rep or report()
    clean = tmp_path / rep["clean_copy"]
    clean.write_bytes(b"\x00" * 64)
    ember = FakeEmber([segs])
    return TR.transcribe(ember, clean, rep, approach=approach, duration=57.25), ember, rep


# ---- contract --------------------------------------------------------------------------------------------
def test_contract_of_transcript_json(tmp_path):
    doc, ember, _ = run(CLEAN_LINES, tmp_path)
    assert {"source", "model", "approach", "segments", "withheld", "check"} <= set(doc)
    assert doc["source"] == "clean" and doc["model"] == "muse-ember-1.0" and doc["approach"] == "whole"
    for s in doc["segments"]:
        assert set(s) == {"start", "end", "speaker", "text"} and isinstance(s["start"], float)
    assert set(doc["check"]) == {"passed", "reasons"} and doc["check"]["passed"] is True
    assert [s["text"] for s in doc["segments"]] == [s["text"] for s in CLEAN_LINES]
    json.dumps(doc)
    # the speakers' names from the exit timeline are given to Ember as a hint
    prompt = ember.calls[0]["parts"][0].text
    assert "Ines Calder, Tobias Wren, Hana Morita" in prompt and "Never invent a name" in prompt
    assert "about 8 seconds at most" in prompt and "split the turn at sentence ends" in prompt


# ---- gate ------------------------------------------------------------------------------------------------
def _no_clean_copy(r):
    r["clean_copy"] = None


@pytest.mark.parametrize("breaks, why", [
    (_no_clean_copy, "no clean copy"),
    (lambda r: r.pop("mask_check"), "not re-checked"),
    (lambda r: r["mask_check"].update(clean_of_secrets=False), "re-check of the clean copy is not clean"),
])
def test_gate_refuses_without_a_clean_rechecked_copy(tmp_path, breaks, why):
    rep = report()
    clean = tmp_path / rep["clean_copy"]
    clean.write_bytes(b"\x00" * 64)
    breaks(rep)
    ember = FakeEmber([CLEAN_LINES])
    doc = TR.transcribe(ember, clean, rep, duration=57.25)
    assert ember.calls == [] and doc["segments"] == [] and doc["check"]["passed"] is False
    assert why in doc["check"]["reasons"][0]


def test_gate_refuses_the_original(tmp_path):
    rep = report()
    orig = tmp_path / "mtgC.mp4"
    orig.write_bytes(b"\x00" * 64)
    ember = FakeEmber([CLEAN_LINES])
    doc = TR.transcribe(ember, orig, rep, duration=57.25)
    assert ember.calls == [] and "not the clean copy" in doc["check"]["reasons"][0]


def test_cli_refuses_and_writes_nothing(tmp_path, monkeypatch):
    rep = report()
    rep["mask_check"]["clean_of_secrets"] = False
    (tmp_path / "report.json").write_text(json.dumps(rep))
    (tmp_path / rep["clean_copy"]).write_bytes(b"\x00" * 64)
    said = []
    code, _ = TR.transcribe_folder(tmp_path / rep["clean_copy"], tmp_path / "report.json", FakeEmber([CLEAN_LINES]),
                                   echo=said.append)
    assert code == 2 and "refused" in said[0] and not (tmp_path / "transcript.json").exists()


def test_cli_writes_transcript_next_to_report(tmp_path, monkeypatch):
    rep = report()
    (tmp_path / "report.json").write_text(json.dumps(rep))
    (tmp_path / rep["clean_copy"]).write_bytes(b"\x00" * 64)
    monkeypatch.setattr("ember_core.EmberClient", lambda **kw: FakeEmber([CLEAN_LINES]))
    monkeypatch.setattr(TR, "run", lambda ember, clip, names, **kw: {"segments": CLEAN_LINES, "usd": 0.001,
                                                                     "calls": ["c1"]})
    code = CLI.main(["transcribe", str(tmp_path / rep["clean_copy"]), "--report", str(tmp_path / "report.json"),
                     "--approach", "whole"])
    doc = json.loads((tmp_path / "transcript.json").read_text())
    assert code == 0 and len(doc["segments"]) == 3 and doc["check"]["passed"]


# ---- withholding ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad, why", [
    ("The card was 5105 1051 0510 5100 on screen.", "value of a finding"),
    ("I typed Copper-Field-31 in the box.", "value of a finding"),
    ("Card 4111 1111 1111 1111 came up.", "Luhn"),
    ("The new Wi-Fi password is Harbor-Blue-88.", "password"),
    ("The deploy key AKIAIOSFODNN7EXAMPLE goes into the vault.", "key format"),
    ("It ends in field three one, I think.", "part of a finding value"),         # a 4+ char piece, spaces ignored
    ("Their budget is forty thousand but they will go higher.", "original muted talk"),
])
def test_line_with_a_secret_is_withheld_without_text(tmp_path, bad, why):
    segs = CLEAN_LINES + [{"start": 15.0, "end": 18.0, "speaker": "Ines Calder", "text": bad}]
    doc, _, _ = run(segs, tmp_path)
    assert len(doc["segments"]) == 3 and len(doc["withheld"]) == 1
    w = doc["withheld"][0]
    assert set(w) == {"start", "end", "reason"} and why in w["reason"]
    assert bad not in json.dumps(doc) and doc["check"]["passed"] is True


def test_line_in_a_muted_span_is_withheld(tmp_path):
    # mask.mute 33–41 (spoken password); exit timeline: guest away 19–25 (old report without mask.away); cut at 45
    segs = CLEAN_LINES + [{"start": 20.0, "end": 23.0, "speaker": "Ines Calder", "text": "Okay she dropped."},
                          {"start": 35.0, "end": 37.0, "speaker": "Tobias Wren", "text": "Something unclear."},
                          {"start": 47.0, "end": 50.0, "speaker": "Ines Calder", "text": "Talk tomorrow."}]
    doc, _, _ = run(segs, tmp_path)
    assert [s["text"] for s in doc["segments"]] == [s["text"] for s in CLEAN_LINES]
    assert [w["start"] for w in doc["withheld"]] == [20.0, 35.0, 47.0]
    assert all("muted or cut span" in w["reason"] for w in doc["withheld"])
    assert "dropped" not in json.dumps(doc) and "tomorrow" not in json.dumps(doc)


def test_muted_words_rule_alone(tmp_path):
    rep = report()
    rep["mask"]["away"] = [[19.75, 25.75]]
    # one ~10 s listening window 15–25 s: "tracker" lands at ≈21.1 s and "licences" at ≈22.2 s, both inside the away
    rep["transcript"] = [{"t": 15.0, "said": "Between us the margin on tracker licences is double"},
                         {"t": 0.0, "said": "Thanks for joining"}]
    seg = {"start": 2.0, "end": 4.0, "speaker": "Ines Calder", "text": "We discussed tracker licences."}
    assert TR.screen_segment(seg, rep, muted=[]) == ["mentions muted talk"]


def test_audible_part_of_a_row_that_straddles_a_mute_is_kept(tmp_path):
    # listening row 27–37 s, 16 words; the mute starts at 33 s (pad 1 s): words 0–7 are audible, 8–15 muted.
    # The finding's context (rows around it, as hotmic/scan.py builds it) holds the same audible words.
    row = "We will look at the payout screens now and the refund flow together then the code"
    rep = report()
    rep["transcript"].append({"t": 27.0, "said": row})
    rep["findings"][2]["context"] = row + " " + ORIG_ROWS[0]["said"]
    segs = CLEAN_LINES + [{"start": 26.0, "end": 27.5, "speaker": "Tobias Wren",
                           "text": "We will look at the payout screens now."},
                          {"start": 15.0, "end": 18.0, "speaker": "Tobias Wren",
                           "text": "And the refund flow together, then the code."}]
    doc, _, _ = run(segs, tmp_path, rep=rep)
    kept = [s["text"] for s in doc["segments"]]
    assert "We will look at the payout screens now." in kept                     # audible: transcribed
    assert [w["start"] for w in doc["withheld"]] == [15.0]                      # muted words: withheld
    assert "repeats text of the original muted talk" in doc["withheld"][0]["reason"]
    assert "refund" not in json.dumps(doc)


def test_context_is_forbidden_whole_when_there_are_no_listening_rows():
    rep = report()
    rep["transcript"] = []
    rep["findings"][2]["context"] = "We will look at the payout screens now"
    seg = {"start": 2.0, "end": 4.0, "speaker": "Ines Calder", "text": "We will look at the payout screens now."}
    assert TR.leak_hits(seg["text"], rep) == ["repeats text of the original muted talk"]


# ---- the original's text never leaves --------------------------------------------------------------------------
def test_report_transcript_is_not_input_or_output(tmp_path):
    rep = report()
    rep["transcript"].append({"t": 2.0, "said": "Thanks for joining, Hana."})
    doc, ember, _ = run(CLEAN_LINES, tmp_path, rep=rep)
    sent = " ".join(getattr(p, "text", "") or "" for p in ember.calls[0]["parts"])
    for r in ORIG_ROWS:
        assert r["said"] not in sent
    out = json.dumps(doc)
    for r in ORIG_ROWS:
        assert r["said"] not in out
    # a line equal to a row of the original's rough text fails the re-check
    assert doc["check"]["passed"] is False or "Thanks for joining, Hana." not in out


def _pieces(v: str, n: int = 4) -> set[str]:
    a = re.sub(r"[^a-z0-9]", "", v.lower())
    return {a[i:i + n] for i in range(len(a) - n + 1)}


def test_no_secret_piece_and_no_muted_original_text_in_output(tmp_path):
    """ORCH leak test: every planted value — whole and every 4+ char piece, with and without spaces — and every
    string of the original's muted talk (report transcript in muted spans, mask_check heard, findings evidence)
    is absent from transcript.json, even when Ember repeats them all."""
    rep = report()
    evil = [{"start": 1.0 + i, "end": 1.5 + i, "speaker": "Ines Calder", "text": t} for i, t in enumerate(
        [f["value"] for f in rep["findings"]] + [f["evidence"] for f in rep["findings"]]
        + [r["said"] for r in ORIG_ROWS] + ["spelled K nine and more", "the value was 5105 1051", "field 31"])]
    doc, _, _ = run(CLEAN_LINES + evil, tmp_path, rep=rep)
    out = json.dumps(doc).lower()
    flat = re.sub(r"[^a-z0-9]", "", out)
    for f in rep["findings"]:
        assert f["value"].lower() not in out
        for p in _pieces(f["value"]):
            assert p not in flat, p
        assert f["evidence"].lower() not in out
    for r in ORIG_ROWS:
        assert r["said"].lower() not in out
    for lg in rep["mask_check"]["log"]:
        for h in lg["heard"]:
            assert not h["said"] or h["said"].lower() not in out
    assert len(doc["segments"]) == 3 and len(doc["withheld"]) == len(evil)
    assert all(set(w) == {"start", "end", "reason"} for w in doc["withheld"])


# ---- chunks ------------------------------------------------------------------------------------------------
def test_spans_cover_with_overlap():
    assert TR.spans(57.0) == [(0.0, 57.0)]
    assert TR.spans(80.0) == [(0.0, 60.0), (54.0, 80.0)]
    assert TR.spans(130.0) == [(0.0, 60.0), (54.0, 114.0), (108.0, 130.0)]


def test_stitch_keeps_each_line_once():
    p0 = {"offset": 0.0, "duration": 60.0, "segments": [
        {"start": 50.0, "end": 54.0, "speaker": "A", "text": "one"},
        {"start": 55.4, "end": 59.9, "speaker": "B", "text": "two from the first piece"}]}
    p1 = {"offset": 55.0, "duration": 25.0, "segments": [
        {"start": 55.0, "end": 55.8, "speaker": "B", "text": "piece"},            # tail of 'two', heard from its middle
        {"start": 57.0, "end": 59.0, "speaker": "C", "text": "three"},
        {"start": 62.0, "end": 64.0, "speaker": "A", "text": "four"}]}
    out = TR.stitch([p1, p0])
    assert [s["text"] for s in out] == ["one", "two from the first piece", "three", "four"]


def test_chunks_call_each_piece_with_its_offset(tmp_path):
    clip = tmp_path / "m.clean.mp4"
    clip.write_bytes(b"\x00" * 64)
    cut_calls = []

    def cutter(src, pcs, work):
        cut_calls.append(pcs)
        outs = []
        for k in range(len(pcs)):
            p = tmp_path / f"p{k}.mp4"
            p.write_bytes(b"\x00" * 64)
            outs.append(p)
        return outs

    by_piece = {"p0.mp4": [{"start": 10.0, "end": 12.0, "speaker": "A", "text": "early"}],
                "p1.mp4": [{"start": 10.0, "end": 12.0, "speaker": "B", "text": "late"}]}

    class PieceEmber(FakeEmber):           # answers by the piece it is given: calls run in parallel
        def chat(self, parts, **kw):
            self.calls.append({"parts": parts, **kw})
            return SimpleNamespace(data={"segments": by_piece[kw["tag"].split()[-1].split("@")[0]]}, usd=0.001,
                                   call_id=f"call-{len(self.calls)}")

    ember = PieceEmber([])
    res = TR.run(ember, clip, ["A", "B"], approach="chunks", duration=80.0, cutter=cutter)
    assert cut_calls == [[(0.0, 60.0), (54.0, 80.0)]] and len(ember.calls) == 2
    assert sorted((s["start"], s["text"]) for s in res["segments"]) == [(10.0, "early"), (64.0, "late")]


# ---- measurement ------------------------------------------------------------------------------------------
def test_wer_normalisation_numbers_case_punctuation():
    assert EV.norm_tokens("Order four seven one six, zero zero nine three.") == ["order", "47160093"]
    assert EV.norm_tokens("order 4716 0093") == ["order", "47160093"]
    assert EV.norm_tokens("Budget is forty thousand, maybe fifty five!") == ["budget", "is", "40000", "maybe", "55"]
    assert EV.norm_tokens("budget is 40,000 maybe 55") == ["budget", "is", "40000", "maybe", "55"]
    assert EV.norm_tokens("Copper Falcon forty two") == EV.norm_tokens("copper falcon 42")
    assert EV.norm_tokens("He's gone.") == ["hes", "gone"]
    assert EV.wer(EV.norm_tokens("Okay, he's gone."), EV.norm_tokens("okay hes gone")) == 0.0
    assert EV.wer(EV.raw_tokens("Okay, he's gone."), EV.raw_tokens("okay hes gone")) == 1.0


def test_score_speaker_and_start():
    ref = [{"speaker": "Maren Ashby", "text": "Hi Raj thanks for joining", "start": 1.0},
           {"speaker": "Raj Patel", "text": "Great happy to be here", "start": 4.0}]
    hyp = [{"start": 1.5, "end": 3.5, "speaker": "Maren Ashby", "text": "Hi Raj, thanks for joining."},
           {"start": 6.0, "end": 8.0, "speaker": "Maren", "text": "Great, happy to be here."}]
    rows = EV.score_lines(ref, hyp)
    a = EV._agg(rows)
    assert a["wer"] == 0.0 and a["words"] == 10 and a["spk"] == 0.5
    assert [r["start_err"] for r in rows] == [0.5, 2.0] and a["start_med"] == 1.25
    ci = EV.bootstrap(rows, n=200)
    assert ci["wer"] == (0.0, 0.0) and 0.0 <= ci["spk"][0] <= ci["spk"][1] <= 1.0


def test_eval_marks_small_samples_not_for_decision(tmp_path, monkeypatch):
    ref = {"key": "mtgA", "title": "t", "names": ["A"], "dur": 5.0, "timed": True, "media": tmp_path / "x.mp4",
           "lines": [{"speaker": "A", "text": "hello there", "start": 1.0}]}
    monkeypatch.setattr(EV, "reference", lambda key, project=None: ref)
    r = EV.run_one(None, "mtgA", "whole", tmp_path, call=lambda *a, **k: {
        "segments": [{"start": 1.0, "end": 2.0, "speaker": "A", "text": "hello there"}], "usd": 0.0, "calls": ["c"]})
    ev = EV.evaluate({"whole": [r]})
    assert ev["whole"]["for_decision"] is False and "NOT FOR DECISION" in EV.markdown(ev)
    assert (tmp_path / "whole" / "mtgA.json").exists()        # cached: a rerun does not pay again
