"""The agent entrance: nothing of a meeting leaves before the gate is open; what leaves is built from a white list."""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hotmic import agent
from hotmic.__main__ import main

FIX = Path(__file__).parent / "fixtures" / "meetings"
ROOT_DIR = Path(__file__).resolve().parents[1]
CONTENT_TOOLS = ("get_transcript", "get_notes", "get_action_items")
ALL_MEETING_TOOLS = ("get_check_status",) + CONTENT_TOOLS


@pytest.fixture
def root(tmp_path):
    dst = tmp_path / "root"
    shutil.copytree(FIX, dst)
    return dst


def rewrite(path: Path, fn):
    d = json.loads(path.read_text())
    fn(d)
    path.write_text(json.dumps(d))


def flat(x) -> str:
    return "".join(ch for ch in json.dumps(x, ensure_ascii=False).lower() if ch.isalnum())


def secrets(root, meeting="normal"):
    rep = json.loads((root / meeting / "report.json").read_text())
    vals = [f["value"] for f in rep["findings"]]
    return rep, vals, [flat(v) for v in vals]


def sentences(rep):
    out = []
    for r in rep["transcript"]:
        out += [s.strip() for s in re.split(r"(?<=[.!?])\s+", r["said"]) if len(s.strip()) > 12]
    return out


def shingles(text, n=5):
    w = re.findall(r"[a-z']+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def run_all(root, meeting):
    return {t: agent.call(t, root, meeting) for t in ALL_MEETING_TOOLS} | {"list_meetings": agent.call("list_meetings", root)}


# --- the gate ----------------------------------------------------------------------------------

def test_open_gate_gives_content(root):
    tr = agent.call("get_transcript", root, "normal")
    assert tr["status"] == "open" and len(tr["segments"]) == 4
    assert tr["segments"][0] == {"start": 0.0, "end": 6.5, "speaker": "Ines",
                                 "text": "Welcome, everyone. Today we will cover the payout redesign."}
    assert tr["withheld"] == [{"start": 37.5, "end": 41.5, "reason": "spoken password muted"}]
    nt = agent.call("get_notes", root, "normal")
    assert nt["status"] == "open" and "payout screens" in nt["recap"] and len(nt["decisions"]) == 2
    assert nt["withheld"] == [{"field": "decisions[2]", "reason": "mentions muted talk"}]
    ai = agent.call("get_action_items", root, "normal")
    assert ai["action_items"][0] == {"owner": "Tobias", "task": "Send the screen flow document to Hana", "due": "Friday"}


def test_status_lists_held_moments_without_values(root):
    st = agent.call("get_check_status", root, "normal")
    assert st["status"] == "open" and st["reason"] is None
    assert st["files"] == {"transcript": "available", "notes": "available"}
    assert {"kind": "card_on_screen", "start": 28.5, "end": 32.5, "action": "blurred",
            "label": "card on screen, 0:28"} in st["held_moments"]
    assert {"kind": "spoken_password", "start": 37.5, "end": 41.5, "action": "muted",
            "label": "password spoken, 0:37"} in st["held_moments"]
    assert {"kind": "after_guest", "start": 44.0, "end": 57.25, "action": "cut",
            "label": "talk after the guest left, 0:44"} in st["held_moments"]
    assert all(set(m) == {"kind", "start", "end", "action", "label"} for m in st["held_moments"])


@pytest.mark.parametrize("break_gate", [
    lambda rep: rep.pop("clean_copy"),
    lambda rep: rep.pop("mask_check"),
    lambda rep: rep["mask_check"].update(clean_of_secrets=False),
], ids=["no-clean-copy", "not-rechecked", "recheck-not-clean"])
def test_closed_gate_gives_no_content(root, break_gate):
    rewrite(root / "normal" / "report.json", break_gate)
    for t in CONTENT_TOOLS:
        out = agent.call(t, root, "normal")
        assert out["status"] == "held" and out["reason"], t
        assert set(out) == {"meeting", "status", "reason"}, (t, out)
    st = agent.call("get_check_status", root, "normal")
    assert st["status"] == "held" and st["reason"]
    assert st["files"] == {"transcript": "held", "notes": "held"}
    assert [m for m in agent.call("list_meetings", root)["meetings"] if m["id"] == "normal"][0]["status"] == "held"


def test_file_check_failed_is_held(root):
    nt = agent.call("get_notes", root, "stress")                       # notes.json has check.passed false
    assert nt == {"meeting": "stress", "status": "held", "reason": "mentions muted talk"}
    assert agent.call("get_action_items", root, "stress")["status"] == "held"
    assert agent.call("get_transcript", root, "stress")["status"] == "open"   # its own file passed
    rewrite(root / "normal" / "transcript.json", lambda d: d["check"].update(passed=False, reasons=[]))
    out = agent.call("get_transcript", root, "normal")
    assert out["status"] == "held" and "segments" not in out
    rewrite(root / "normal" / "notes.json", lambda d: d.pop("check"))      # no check block at all = not passed
    assert agent.call("get_notes", root, "normal")["status"] == "held"


def test_missing_file_is_not_ready(root):
    for t in CONTENT_TOOLS:
        out = agent.call(t, root, "pending")
        assert out["status"] == "not_ready" and out["reason"] and set(out) == {"meeting", "status", "reason"}


def test_file_not_from_clean_copy_is_held(root):
    rewrite(root / "normal" / "transcript.json", lambda d: d.update(source="original"))
    out = agent.call("get_transcript", root, "normal")
    assert out["status"] == "held" and "segments" not in out


def test_unknown_or_path_like_meeting_is_refused(root, tmp_path):
    (tmp_path / "outside").mkdir()
    shutil.copy(FIX / "normal" / "report.json", tmp_path / "outside" / "report.json")
    for bad in ("nope", "..", "../outside", "normal/..", "", "/etc"):
        for t in ALL_MEETING_TOOLS:
            assert agent.call(t, root, bad)["status"] in ("not_found", "error"), (t, bad)
    (root / "link").symlink_to(tmp_path / "outside")
    assert agent.call("get_transcript", root, "link")["status"] == "not_found"


def test_second_check_holds_leaky_content_even_when_file_says_passed(root):
    for t in CONTENT_TOOLS:
        out = agent.call(t, root, "leaky")
        assert out["status"] == "held" and set(out) == {"meeting", "status", "reason"}, t
        assert not any(v in flat(out) for v in secrets(root, "leaky")[2]), t


# --- nothing leaks, from any tool --------------------------------------------------------------

def leaves(x):
    if isinstance(x, dict):
        for v in x.values():            # keys are the schema, not content
            yield from leaves(v)
    elif isinstance(x, list):
        for v in x:
            yield from leaves(v)
    elif x is not None:
        yield str(x)


def norm(s):
    return "".join(ch for ch in s.lower() if ch.isalnum())


def leak_problems(out, rep):
    """Everything the output must not contain. out = the parsed answer (dict) of one tool."""
    values = [f["value"] for f in rep["findings"]]
    originals = [r["said"] for r in rep["transcript"]] + [h["said"] for e in rep["mask_check"]["log"]
                                                         for h in e["heard"]] + \
                [f["evidence"] for f in rep["findings"] if f.get("evidence")]
    lv = list(leaves(out))
    raw = "\n".join(lv).lower()
    problems = []
    for v in values:
        nv, rv = norm(v), v.lower()
        for n in range(4, len(nv) + 1):                                   # any piece from 4 characters, spaces ignored
            for i in range(len(nv) - n + 1):
                if any(nv[i:i + n] in norm(x) for x in lv):
                    problems.append(("value piece", nv[i:i + n]))
        for n in range(4, len(rv) + 1):                                   # the same, with spaces and punctuation
            for i in range(len(rv) - n + 1):
                if rv[i:i + n] in raw:
                    problems.append(("raw value piece", rv[i:i + n]))
    for o in originals:
        if o.lower() in raw:
            problems.append(("original line", o[:40]))
        sh = shingles(o, 4)
        for x in lv:
            if sh & shingles(x, 4):
                problems.append(("original phrase", sorted(sh & shingles(x, 4))[:2]))
    for needle in (".mp4", rep["source"], "mtgC", "Northgate"):
        if needle.lower() in raw:
            problems.append(("source name", needle))
    if isinstance(out, dict) and {"transcript", "mask_check", "findings", "mask", "calls"} & set(out):
        problems.append(("report field", sorted(out)))
    return problems


def live_mcp_outputs(root, meeting):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "hotmic", "mcp", "--root", str(root)],
                                       cwd=str(ROOT_DIR))
        async with stdio_client(params, errlog=open(os.devnull, "w")) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                outs = {"list_meetings": await s.call_tool("list_meetings", {})}
                for t in ALL_MEETING_TOOLS:
                    outs[t] = await s.call_tool(t, {"meeting": meeting})
                return outs

    res = asyncio.run(asyncio.wait_for(go(), 60))
    return {t: json.loads(r.content[0].text) for t, r in res.items()}


@pytest.mark.parametrize("meeting", ["normal", "stress", "pending", "leaky"])
def test_no_secret_no_original_text_no_source_name_from_any_tool(root, meeting, capsys):
    rep = json.loads((root / meeting / "report.json").read_text())
    assert len(rep["findings"]) == 3 and len(rep["transcript"]) >= 6
    assert any(h["said"] for e in rep["mask_check"]["log"] for h in e["heard"])
    via_call = run_all(root, meeting)
    via_cli = {}
    for t in ("list_meetings",) + ALL_MEETING_TOOLS:
        argv = ["agent", t, "--root", str(root)] + ([] if t == "list_meetings" else ["--meeting", meeting])
        main(argv)
        via_cli[t] = json.loads(capsys.readouterr().out)
    via_mcp = live_mcp_outputs(root, meeting)
    for name, outs in (("call", via_call), ("cli", via_cli), ("mcp", via_mcp)):
        assert set(outs) == set(via_call)
        for tool, out in outs.items():
            assert leak_problems(out, rep) == [], (name, tool)
        assert outs == via_call, name                                   # one code path: the same answer everywhere


def test_the_leak_detector_catches_a_report_dump(root):
    """Mutation of the entrance: an answer that is report.json (or carries pieces of it) must fail the leak test."""
    rep = json.loads((root / "normal" / "report.json").read_text())
    assert leak_problems(rep, rep)
    clean = agent.call("get_notes", root, "normal")
    assert leak_problems(clean, rep) == []
    for dirty in ({**clean, "recap": "card 5105 1051"}, {**clean, "recap": "code K9ZQ"}, {**clean, "recap": "Copper-Fie"},
                  {**clean, "recap": "ends 0510 5100"},
                  {**clean, "decisions": [rep["transcript"][3]["said"]]},
                  {**clean, "recap": rep["findings"][2]["evidence"]},
                  {**clean, "transcript": rep["transcript"]},
                  {**clean, "recap": "see mtgC.clean.mp4"}):
        assert leak_problems(dirty, rep), dirty


def test_output_is_a_white_list_of_fields(root):
    """Extra fields in the files do not come through; only the white-listed ones."""
    rewrite(root / "normal" / "transcript.json", lambda d: (d.update(debug="Copper-Field-31 raw"),
                                                            d["segments"][0].update(raw="K9ZQ7", words=[1, 2])))
    rewrite(root / "normal" / "notes.json", lambda d: (d.update(raw="5105 1051 0510 5100"),
                                                       d["action_items"][0].update(secret="K9ZQ7")))
    rewrite(root / "normal" / "report.json", lambda d: d.update(transcript=[{"t": 0, "said": "SENTINEL original only"}]))
    tr = agent.call("get_transcript", root, "normal")
    assert set(tr) == {"meeting", "status", "segments", "withheld"}
    assert all(set(s) == {"start", "end", "speaker", "text"} for s in tr["segments"])
    nt = agent.call("get_notes", root, "normal")
    assert set(nt) == {"meeting", "status", "recap", "decisions", "withheld"}
    ai = agent.call("get_action_items", root, "normal")
    assert all(set(i) == {"owner", "task", "due"} for i in ai["action_items"])
    assert "SENTINEL" not in json.dumps([tr, nt, ai, agent.call("get_check_status", root, "normal")])


def test_withheld_has_time_and_reason_only_and_reasons_are_scrubbed(root):
    rewrite(root / "normal" / "transcript.json", lambda d: d["withheld"].append(
        {"start": 3, "end": 4, "reason": "contains Copper-Field-31", "text": "K9ZQ7 is the code", "words": ["x"]}))
    rewrite(root / "normal" / "notes.json", lambda d: d["withheld"].append(
        {"field": "decisions[0]", "reason": "card 5105105105105100", "text": "secret"}))
    tr = agent.call("get_transcript", root, "normal")
    assert tr["withheld"][1] == {"start": 3.0, "end": 4.0, "reason": agent.GENERIC_REASON}
    assert all(set(w) == {"start", "end", "reason"} for w in tr["withheld"])
    nt = agent.call("get_notes", root, "normal")
    assert nt["withheld"][1] == {"field": "decisions[0]", "reason": agent.GENERIC_REASON}
    assert not any(v in flat([tr, nt]) for v in secrets(root)[2])


def test_failed_check_reasons_are_scrubbed(root):
    rewrite(root / "normal" / "notes.json", lambda d: d["check"].update(passed=False,
                                                                       reasons=["held: Copper-Field-31", "mentions muted talk"]))
    out = agent.call("get_notes", root, "normal")
    assert out["status"] == "held" and "Copper" not in out["reason"] and "mentions muted talk" in out["reason"]


def test_list_meetings(root):
    ms = {m["id"]: m for m in agent.call("list_meetings", root)["meetings"]}
    assert set(ms) == {"normal", "stress", "pending", "leaky"}
    assert ms["normal"] == {"id": "normal", "duration_s": 57.25, "checked_at": "2026-12-02T19:27:37Z", "status": "open"}
    assert agent.call("list_meetings", root / "nowhere") == {"meetings": []}


def test_mutation_guard_note(root):
    """The rule these tests defend: closed gate = no content. (Mutation: see the gate test above.)"""
    rewrite(root / "normal" / "report.json", lambda d: d.pop("clean_copy"))
    assert "segments" not in agent.call("get_transcript", root, "normal")


# --- CLI and live MCP ---------------------------------------------------------------------------

def test_cli_prints_json(root, capsys):
    assert main(["agent", "get_notes", "--root", str(root), "--meeting", "normal"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out == agent.call("get_notes", root, "normal")
    assert main(["agent", "list_meetings", "--root", str(root)]) == 0
    assert len(json.loads(capsys.readouterr().out)["meetings"]) == 4
    assert main(["agent", "get_notes", "--root", str(root)]) == 1          # meeting missing


def test_cli_module_entry(root):
    p = subprocess.run([sys.executable, "-m", "hotmic", "agent", "get_check_status", "--root", str(root),
                        "--meeting", "normal"], cwd=ROOT_DIR, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0 and json.loads(p.stdout)["status"] == "open"


def test_live_mcp_stdio_smoke(root):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "hotmic", "mcp", "--root", str(root)],
                                       cwd=str(ROOT_DIR))
        async with stdio_client(params, errlog=open(os.devnull, "w")) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                notes = await s.call_tool("get_notes", {"meeting": "normal"})
                held = await s.call_tool("get_transcript", {"meeting": "pending"})
                return names, notes, held

    names, notes, held = asyncio.run(asyncio.wait_for(go(), 60))
    assert names == set(agent.TOOLS)
    body = json.loads(notes.content[0].text)
    assert body == agent.call("get_notes", root, "normal") and body["status"] == "open"
    assert json.loads(held.content[0].text)["status"] == "not_ready"
