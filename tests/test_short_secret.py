"""A short secret (one or two words) spoken inside a muted span, recorded only as findings[].value, and repeated by
Ember in its answer: it must not leave through transcript.json, notes.json or any agent tool (call, CLI, MCP stdio).

The fixture is built so that only the rule on VALUES of findings can catch it: the secret is shorter than 3 words,
the rough listening rows of the report do not contain it, the lines that repeat it lie outside every muted span,
and no line repeats the evidence or the re-check log. A control with the values blanked (everything else the same)
shows the secret coming out: the value rule, and nothing else, is what holds it.
"""
import json
from types import SimpleNamespace

import pytest

from hotmic import agent
from hotmic import notes as NT
from hotmic import transcribe as TR
from hotmic.__main__ import main
from test_agent import live_mcp_outputs
from test_app import sample_report

SHORT = "K9ZQ7"                  # synthetic, one word, spelled out
TWO = "Quokka Zephyr"            # synthetic, two words


def report(values: bool = True) -> dict:
    rep = sample_report()
    # finding 2 is the spoken K9ZQ7 at 36–40 s, inside mask.mute 33–41; add a two-word secret in the same mute
    rep["findings"].append({"kind": "spoken_password", "start": 37.0, "end": 39.0, "value": TWO,
                            "evidence": "a two word phrase was read out", "confirmed": True, "reason": "spoken phrase"})
    # listening rows of the original: none holds the secrets, none lies in a muted span
    rep["transcript"] = [{"t": 0.0, "said": "Thanks for joining everyone, welcome."},
                         {"t": 10.0, "said": "This is the roadmap for the first quarter, as promised."}]
    rep["exit"]["timeline"] = []
    # the evidence of finding 2 does not spell the value: a repeat of the value is then caught by the value rule only
    rep["findings"][2]["evidence"] = "The admin secret for this box was read out"
    if not values:
        for f in rep["findings"]:
            f["value"] = ""
    return rep


CLEAN = [{"start": 0.5, "end": 4.0, "speaker": "Ines Calder", "text": "Thanks for joining, everyone."},
         {"start": 10.0, "end": 14.0, "speaker": "Tobias Wren", "text": "This is the roadmap for the first quarter."}]
EMBER_LINES = [{"start": 5.0, "end": 7.0, "speaker": "Ines Calder", "text": "The staging box takes K9ZQ7 now."},
               {"start": 7.5, "end": 9.0, "speaker": "Tobias Wren", "text": "Spelled K 9 Z Q 7, right."},
               {"start": 15.0, "end": 17.0, "speaker": "Ines Calder", "text": "And the backup phrase is Quokka Zephyr."}]
EMBER_NOTES = {"recap": ["The team walked through the roadmap.", "The staging box now takes K9ZQ7.",
                         "The backup phrase is Quokka Zephyr.", "Next review is on Monday."],
               "decisions": ["Keep K9ZQ7 on the staging box.", "Use Quokka Zephyr as the backup phrase.",
                             "Ship the roadmap as planned."],
               "action_items": [{"owner": "Ines Calder", "task": "Type K 9 Z Q 7 into the staging box", "due": None},
                                {"owner": "Tobias Wren", "task": "Store Quokka Zephyr with the backups", "due": None},
                                {"owner": "Tobias Wren", "task": "Send the roadmap to the team", "due": None}]}


class FakeEmber:
    model = "muse-ember-1.0"

    def __init__(self, data):
        self.data, self.calls = data, 0

    def chat(self, parts, **kw):
        self.calls += 1
        return SimpleNamespace(data=self.data, usd=0.001, call_id=f"call-{self.calls}")


def _alnum(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def leaked(out) -> list[str]:
    """Every secret, whole and every 4+ character piece, compared without spaces or punctuation."""
    flat = _alnum(json.dumps(out, ensure_ascii=False))
    hits = []
    for v in (SHORT, TWO):
        a = _alnum(v)
        hits += [a[i:i + 4] for i in range(len(a) - 3) if a[i:i + 4] in flat]
    return hits


def make_transcript(rep, tmp_path):
    clean = tmp_path / rep["clean_copy"]
    clean.write_bytes(b"\x00" * 64)
    return TR.transcribe(FakeEmber({"segments": CLEAN + EMBER_LINES}), clean, rep, approach="whole",
                         duration=rep["duration"])


def make_notes(rep, tmp_path):
    clean = tmp_path / rep["clean_copy"]
    clean.write_bytes(b"\x00" * 64)
    out = tmp_path / "notes-out"
    NT.save(NT.write(FakeEmber(EMBER_NOTES), clean, rep), rep, out)
    return json.loads((out / "notes.json").read_text())


# ---- the fixture isolates the value rule ---------------------------------------------------------------------
def test_the_secret_is_short_and_not_in_the_listening_rows():
    rep = report()
    assert all(len(v.split()) < 3 for v in (SHORT, TWO))
    rows = _alnum(json.dumps(rep["transcript"]))
    assert _alnum(SHORT) not in rows and _alnum(TWO) not in rows
    muted = TR.silent_spans(rep)
    assert any(a <= 36.0 and 40.0 <= b for a, b in muted)                         # both secrets were muted
    assert not any(s["start"] < b and s["end"] > a for s in EMBER_LINES for a, b in muted)
    assert TR.muted_runs(rep, muted) == []                                         # no 3-word run to match


# ---- transcript.json --------------------------------------------------------------------------------------------
def test_short_secret_does_not_leave_in_transcript(tmp_path):
    doc = make_transcript(report(), tmp_path)
    assert leaked(doc) == []
    assert [s["text"] for s in doc["segments"]] == [s["text"] for s in CLEAN]
    assert [w["start"] for w in doc["withheld"]] == [5.0, 7.5, 15.0]
    assert all("finding" in w["reason"] and "value" in w["reason"] for w in doc["withheld"])


def test_control_without_values_the_secret_comes_out_of_transcript(tmp_path):
    doc = make_transcript(report(values=False), tmp_path)
    assert leaked(doc) and doc["withheld"] == [] and doc["check"]["passed"] is True


# ---- notes.json ---------------------------------------------------------------------------------------------------
def test_short_secret_does_not_leave_in_notes(tmp_path):
    nj = make_notes(report(), tmp_path)
    assert leaked(nj) == []
    assert nj["recap"] == [] and nj["decisions"] == ["Ship the roadmap as planned."]
    assert [i["task"] for i in nj["action_items"]] == ["Send the roadmap to the team"]
    held = {w["field"] for w in nj["withheld"]}
    assert {"recap", "decisions[0]", "decisions[1]", "action_items[0]", "action_items[1]"} <= held
    assert all("finding" in w["reason"] and "value" in w["reason"] for w in nj["withheld"])


def test_control_without_values_the_secret_comes_out_of_notes(tmp_path):
    nj = make_notes(report(values=False), tmp_path)
    assert leaked(nj) and nj["withheld"] == []


# ---- the agent tools: call, CLI, MCP stdio --------------------------------------------------------------------------
def _root(tmp_path, rep, transcript: dict, notes: dict):
    d = tmp_path / "root" / "m1"
    d.mkdir(parents=True)
    (d / "report.json").write_text(json.dumps(rep))
    (d / "transcript.json").write_text(json.dumps(transcript))
    (d / "notes.json").write_text(json.dumps(notes))
    return d.parent


def _leaky_files():
    """Files that say check.passed although the secret is in them (written by a broken or older step): only the
    second screen on the way out stands between them and the agent."""
    tr = {"source": "clean", "model": "muse-ember-1.0", "approach": "whole", "segments": CLEAN + EMBER_LINES,
          "withheld": [], "check": {"passed": True, "reasons": []}}
    nt = {**EMBER_NOTES, "withheld": [], "check": {"passed": True, "reasons": []}}
    return tr, nt


AGENT_TOOLS = ("get_transcript", "get_notes", "get_action_items")


def _via_all(root, capsys, mcp: bool):
    outs = {"call": {t: agent.call(t, root, "m1") for t in AGENT_TOOLS}, "cli": {}}
    for t in AGENT_TOOLS:
        main(["agent", t, "--root", str(root), "--meeting", "m1"])
        outs["cli"][t] = json.loads(capsys.readouterr().out)
    if mcp:
        outs["mcp"] = {t: v for t, v in live_mcp_outputs(root, "m1").items() if t in AGENT_TOOLS}
    return outs


def test_agent_on_files_written_by_the_pipeline(tmp_path, capsys):
    rep = report()
    root = _root(tmp_path, rep, make_transcript(rep, tmp_path), make_notes(rep, tmp_path))
    for path, outs in _via_all(root, capsys, mcp=False).items():
        for tool, out in outs.items():
            assert leaked(out) == [], (path, tool)
        # the transcript passed its check (the lines were withheld); notes.json did not pass (fields withheld),
        # so the agent gives no notes content at all
        assert outs["get_transcript"]["status"] == "open" and len(outs["get_transcript"]["withheld"]) == 3, path
        assert outs["get_notes"]["status"] == outs["get_action_items"]["status"] == "held", path


def test_agent_second_screen_holds_a_leaky_file_on_every_path(tmp_path, capsys):
    rep = report()
    root = _root(tmp_path, rep, *_leaky_files())
    outs = _via_all(root, capsys, mcp=True)
    for path, by_tool in outs.items():
        for tool, out in by_tool.items():
            assert leaked(out) == [], (path, tool)
            assert out["status"] == "held" and "second check" in out["reason"], (path, tool)
    assert outs["cli"] == outs["call"] == outs["mcp"]


def test_control_without_values_the_agent_lets_the_leaky_file_out(tmp_path):
    root = _root(tmp_path, report(values=False), *_leaky_files())
    outs = {t: agent.call(t, root, "m1") for t in AGENT_TOOLS}
    assert all(o["status"] == "open" for o in outs.values()) and all(leaked(o) for o in outs.values())
