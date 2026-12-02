"""Offline tests for notes.json (hotmic/notes.py): Ember is replaced, no network, no ffmpeg."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import chat_ok
from hotmic import __main__ as CLI
from hotmic import notes as NT
from hotmic.app import page as PG
from test_app import sample_report

DEMO = Path(__file__).resolve().parent / "fixtures" / "demo-normal-report.json"   # full report of the demo Normal run (hotmic/demo ships the trimmed export)
CANARY = "Zebrafish quarterly canary phrase from the original"          # stands for the original's rough transcript

RECAP = ["Ines and Tobias walked Hana through the new payout screens.",
         "The Q1 roadmap includes Supplier portal v2.",
         "The wallet page shows how a saved card appears.",
         "Hana said the roadmap looks reasonable."]
GOOD = {"recap": RECAP,
        "decisions": ["Keep the Q1 roadmap as shown."],
        "action_items": [{"owner": "Tobias", "task": "Send Hana the payout screen designs.", "due": "Friday"},
                         {"owner": "Hana Morita", "task": "Review the roadmap with her team.", "due": None}]}


def report():
    rep = sample_report()
    rep["exit"]["timeline"] = [
        {"t": 0.0, "event": "present", "name": "ines calder", "external": False},
        {"t": 0.0, "event": "present", "name": "tobias wren", "external": False},
        {"t": 0.0, "event": "present", "name": "hana morita", "external": True},
        {"t": 45.0, "event": "left", "name": "hana morita", "external": True}]
    rep["transcript"] = [{"t": 0.0, "said": f"Thanks for joining. {CANARY}. I will send the designs by Friday."},
                         {"t": 10.0, "said": "Looks good to me."}]
    return rep


class FakeEmber:
    def __init__(self, data):
        self.data, self.calls = data, []

    def chat(self, parts, **kw):
        self.calls.append({"parts": parts, **kw})
        return SimpleNamespace(data=json.loads(json.dumps(self.data)), usd=0.0019, call_id="call-n")


def run(data, tmp_path, rep=None):
    rep = rep or report()
    clean = tmp_path / rep["clean_copy"]
    clean.write_bytes(b"\x00" * 64)
    ember = FakeEmber(data)
    return NT.write(ember, clean, rep), ember, rep


def test_clean_notes_pass_with_owners_from_the_participants(tmp_path):
    n, ember, _ = run(GOOD, tmp_path)
    assert n["check"] == {"passed": True, "reasons": []} and n["withheld"] == []
    assert n["recap"] == RECAP and n["decisions"] == GOOD["decisions"]
    assert n["action_items"] == [{"owner": "Tobias Wren", "task": "Send Hana the payout screen designs.", "due": "Friday"},
                                 {"owner": "Hana Morita", "task": "Review the roadmap with her team.", "due": None}]
    assert set(NT.as_json(n)) == {"recap", "decisions", "action_items", "withheld", "check"}
    call = ember.calls[0]
    assert [p.kind for p in call["parts"]] == ["text", "video"] and call["schema"] is NT.SCHEMA
    assert "Ines Calder, Tobias Wren, Hana Morita" in call["parts"][0].text


@pytest.mark.parametrize("owner", ["Marcus", "the client", "Sam Altman", ""])
def test_owner_who_is_not_a_participant_becomes_unassigned(tmp_path, owner):
    data = {**GOOD, "action_items": [{"owner": owner, "task": "Send the designs.", "due": None}]}
    n, _, _ = run(data, tmp_path)
    assert n["action_items"][0]["owner"] == "unassigned"


def test_ambiguous_first_name_is_unassigned():
    assert NT.match_owner("Hana", ["Hana Morita", "Hana Lee"]) == "unassigned"
    assert NT.match_owner("morita", ["Hana Morita", "Hana Lee"]) == "Hana Morita"


def test_due_not_heard_becomes_null_and_is_reported(tmp_path):
    data = {**GOOD, "action_items": [{"owner": "Tobias", "task": "Send the designs.", "due": "March 3"}]}
    n, _, _ = run(data, tmp_path)
    assert n["action_items"][0]["due"] is None
    assert n["withheld"] == [{"field": "action_items[0].due", "reason": "due date not heard in the unmuted recording"}]


@pytest.mark.parametrize("field, item, why", [
    ("decisions[0]", {"decisions": ["Use card 5105 1051 0510 5100 for the pilot."]}, "value of a finding"),
    ("decisions[0]", {"decisions": ["Charge 4111 1111 1111 1111 next month."]}, "Luhn"),
    ("action_items[0]", {"action_items": [{"owner": "Tobias", "task": "Set the Wi-Fi password is Harbor-Blue-88.",
                                           "due": None}]}, "password"),
    ("action_items[0]", {"action_items": [{"owner": "Ines", "task": "Rotate AKIAIOSFODNN7EXAMPLE.", "due": None}]},
     "key format"),
    ("recap", {"recap": RECAP[:3] + ["The admin password is Copper-Field-31."]}, "value of a finding"),
])
def test_each_field_with_a_secret_is_withheld_without_its_text(tmp_path, field, item, why):
    data = {**GOOD, **item}
    n, _, rep = run(data, tmp_path)
    hit = [w for w in n["withheld"] if w["field"] == field]
    assert hit and any(why in w["reason"] for w in hit) and n["check"]["passed"] is False
    blob = json.dumps(NT.as_json(n)) + NT.recipient_report(rep, n)
    bad = (item.get("decisions") or [x["task"] for x in item.get("action_items", [])] or item["recap"][-1:])[0]
    assert bad not in blob
    if field != "recap":       # one bad item does not take the rest with it
        assert n["recap"] == RECAP


def demo_report():
    rep = json.loads(DEMO.read_text())
    assert rep["mask"].get("away"), "the demo check stores the away window"
    del rep["mask"]["away"]                     # as an older check: notes fill it from the timeline
    return rep


def test_hosts_aside_while_the_guest_was_away_is_withheld_by_code(tmp_path):
    data = {**GOOD, "decisions": ["Explain the delay on the portal next week."],
            "action_items": [{"owner": "Ines", "task": "Explain the portal delay to Northgate next week.", "due": "next week"},
                             {"owner": "Tobias", "task": "Draft the estimate and price the next phase higher.", "due": None}]}
    rep = demo_report()
    n, _, _ = run(data, tmp_path, rep)
    fields = {}
    for w in n["withheld"]:
        fields.setdefault(w["field"], []).append(w["reason"])
    assert set(fields) == {"decisions[0]", "action_items[0]", "action_items[1]"}
    assert all("mentions muted talk" in r for r in fields.values())
    assert n["decisions"] == [] and n["action_items"] == [] and n["recap"] == RECAP


def test_original_transcript_never_goes_in_or_out(tmp_path):
    data = {**GOOD}
    n, ember, rep = run(data, tmp_path)
    sent = json.dumps([p.text or "" for p in ember.calls[0]["parts"]]) + json.dumps(
        {k: v for k, v in ember.calls[0].items() if k != "parts"}, default=str)
    out = json.dumps(NT.as_json(n)) + NT.recipient_report(rep, n)
    for said in [r["said"] for r in rep["transcript"]] + [CANARY, "Zebrafish"]:
        assert said not in sent and said not in out
    assert all(p.kind in ("text", "video") for p in ember.calls[0]["parts"])


def test_gate_no_call_before_a_clean_rechecked_copy(tmp_path):
    rep = {**report(), "mask_check": {"clean_of_secrets": False, "log": []}}
    n, ember, _ = run(GOOD, tmp_path, rep)
    assert ember.calls == [] and n["check"]["passed"] is False
    assert n["withheld"] == [{"field": "notes", "reason": "the re-check of the clean copy is not clean"}]


def test_recipient_report_puts_decisions_and_action_items_under_the_recap(tmp_path):
    n, _, rep = run(GOOD, tmp_path)
    txt = NT.recipient_report(rep, n)
    a, d, i, h = (txt.index(x) for x in ("Recap (written by Muse Ember", "Decisions:", "Action items:",
                                         "This recording was checked by Hot Mic"))
    assert a < d < i < h
    assert "- Tobias Wren: Send Hana the payout screen designs. (due Friday)" in txt
    assert "- Hana Morita: Review the roadmap with her team." in txt
    assert NT.as_recap(n)["attached"] is True
    assert "Recap attached" in PG.render({**rep, "recap": NT.as_recap(n)}, mode="static")


def test_cli_notes_to_another_folder_leaves_the_report_untouched(tmp_path, monkeypatch):
    rep = report()
    folder, out = tmp_path / "run", tmp_path / "out"
    folder.mkdir()
    (folder / "report.json").write_text(json.dumps(rep))
    (folder / rep["clean_copy"]).write_bytes(b"0")
    before = (folder / "report.json").read_text()
    monkeypatch.setattr("ember_core.EmberClient", lambda **kw: FakeEmber(GOOD))
    assert CLI.main(["notes", str(folder / rep["clean_copy"]), "--report", str(folder / "report.json"),
                     "--out", str(out)]) == 0
    assert (folder / "report.json").read_text() == before and not (folder / "notes.json").exists()
    got = json.loads((out / "notes.json").read_text())
    assert got["check"]["passed"] is True and got["action_items"][0]["owner"] == "Tobias Wren"
    assert "Action items:" in (out / "recipient-report.txt").read_text()


def test_cli_notes_in_the_report_folder_updates_it(tmp_path, monkeypatch):
    rep = report()
    folder = tmp_path / "run"
    folder.mkdir()
    (folder / "report.json").write_text(json.dumps(rep))
    (folder / rep["clean_copy"]).write_bytes(b"0")
    monkeypatch.setattr("ember_core.EmberClient", lambda **kw: FakeEmber(GOOD))
    assert CLI.main(["notes", str(folder / rep["clean_copy"]), "--report", str(folder / "report.json")]) == 0
    got = json.loads((folder / "report.json").read_text())
    assert got["recap"]["attached"] is True and got["notes"]["decisions"] == GOOD["decisions"]


def test_check_notes_flag_off_by_default_and_on_when_asked(tmp_path, monkeypatch):
    from hotmic.app import check as CK
    from test_app import _fake_grab
    monkeypatch.setattr(CK.S, "scan", lambda path, out_dir, **kw: report())
    monkeypatch.setattr(CK.FR, "ffmpeg_grab", lambda *a, **k: _fake_grab)
    monkeypatch.setattr(CK.shutil, "which", lambda b: "/usr/bin/" + b)
    rec = tmp_path / "mtgC.mp4"
    rec.write_bytes(b"0")
    ember = FakeEmber(GOOD)
    rep = CK.check(rec, tmp_path / "a", ember=ember, echo=lambda *_: None)
    assert "notes" not in rep and ember.calls == [] and not (tmp_path / "a" / "notes.json").exists()
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "mtgC.clean.mp4").write_bytes(b"0")
    rep = CK.check(rec, tmp_path / "b", ember=ember, echo=lambda *_: None, notes=True)
    assert len(ember.calls) == 1 and rep["recap"]["attached"] is True
    assert json.loads((tmp_path / "b" / "notes.json").read_text())["check"]["passed"] is True
    assert "Decisions:" in (tmp_path / "b" / "recipient-report.txt").read_text()
    assert CANARY not in (tmp_path / "b" / "notes.json").read_text()


def test_real_client_body_offline(tmp_path, make_client, api):
    api.add("/chat/completions", body=chat_ok(json.dumps(GOOD), prompt=15000, completion=200))
    rep = report()
    clean = tmp_path / "mtgC.clean.mp4"
    clean.write_bytes(b"\x00" * 128)
    n = NT.write(make_client(lane="ct0212-nt-notes", budget="0.10"), clean, rep)
    body = api.calls[-1]["body"]
    assert n["check"]["passed"] is True and n["usd"] > 0
    assert body["response_format"]["json_schema"]["name"] == "hot_mic_notes"
    assert CANARY not in json.dumps(body)


# ---- strict leak test (ORCH): planted secrets, any 4+ character piece of them, and any line of the original's
# muted / secret text never appear in notes.json or in the recipient note ------------------------------------
TAIL_LINE = "Okapi ledger whisper we should price the next phase higher"      # original, inside the cut tail
HEARD_LINE = "spelled K nine and then the walrus"                            # re-check round that leaked


def leak_report():
    rep = report()
    rep["transcript"].append({"t": 46.0, "said": TAIL_LINE})
    rep["mask_check"]["log"][0]["heard"][0]["said"] = HEARD_LINE
    return rep


def originals(rep):
    lines = [r["said"] for r in rep["transcript"] if r["t"] >= rep["mask"]["cut_at"]]
    lines += [h["said"] for e in rep["mask_check"]["log"] if e["leaks"] for h in e["heard"]]
    lines += [f["evidence"] for f in rep["findings"]]
    return lines


def assert_no_leak(rep, notes):
    def values(x):          # every text VALUE of notes.json (the contract's own keys, e.g. "field", are not text)
        if isinstance(x, dict):
            return [s for v in x.values() for s in values(v)]
        if isinstance(x, list):
            return [s for v in x for s in values(v)]
        return [x] if isinstance(x, str) else []
    out = "\n".join(values(NT.as_json(notes))) + "\n" + NT.recipient_report(rep, notes)
    flat = NT._alnum(out)
    for f in rep["findings"]:
        if not f["confirmed"]:
            continue
        v = NT._alnum(f["value"])
        assert f["value"] not in out and v not in flat
        for i in range(len(v) - 3):
            assert v[i:i + 4] not in flat, (f["value"], v[i:i + 4])
    words = NT._seq(out)
    grams = NT._grams(words)
    for line in originals(rep):
        assert line not in out
        assert not NT._grams(NT._seq(line)) & grams, line


LEAKY = {
    "recap": RECAP[:3] + ["The yaml shows Copper wiring next to the mail host."],                 # piece "copp"
    "decisions": ["Use ticket 1051 for the pilot.",                                                # piece "1051"
                  "Read back five one zero five later.",                                           # piece as words
                  "Okay so K9ZQ goes in the vault.",                                               # piece "k9zq"
                  "The admin password for this box is shared."],                                    # evidence quote
    "action_items": [{"owner": "Ines", "task": "Price the next phase higher after the call.", "due": None},   # tail
                     {"owner": "Tobias", "task": "Check it was spelled K nine and then fixed.", "due": None},  # heard
                     {"owner": "Hana", "task": "Review the roadmap with her team.", "due": None}],
}


def test_strict_no_leak_with_a_clean_answer(tmp_path):
    n, _, rep = run(GOOD, tmp_path, leak_report())
    assert n["check"]["passed"] is True
    assert_no_leak(rep, n)


def test_strict_no_leak_when_the_model_leaks_pieces_and_quotes(tmp_path):
    n, _, rep = run(LEAKY, tmp_path, leak_report())
    assert_no_leak(rep, n)
    kept = [it["task"] for it in n["action_items"]]
    assert kept == ["Review the roadmap with her team."] and n["decisions"] == [] and n["recap"] == []
    reasons = {w["field"]: w["reason"] for w in n["withheld"]}
    assert reasons["recap"] == "contains a piece of a finding value"
    assert reasons["decisions[3]"] == "quotes muted or secret talk of the original"
    assert reasons["action_items[1]"] == "quotes muted or secret talk of the original"


def test_the_leak_check_itself_fires_on_original_text():
    rep = leak_report()
    for line in originals(rep):
        bad = {"recap": [], "decisions": [line], "action_items": [], "withheld": [], "check": {"passed": True, "reasons": []}}
        with pytest.raises(AssertionError):
            assert_no_leak(rep, bad)


def test_what_the_final_clean_round_heard_is_not_treated_as_muted():
    rep = leak_report()
    rep["mask_check"]["log"][0]["heard"][0]["said"] = "here is how a saved card shows up and the admin"
    rep["mask_check"]["log"][1]["heard"][0]["said"] = "here is how a saved card shows up"
    assert NT.screen("The wallet page shows how a saved card shows up.", rep) == []
    assert NT.screen("They said the admin thing again.", rep) == []
    rep["mask_check"]["log"][1]["heard"][0]["said"] = ""
    assert NT.screen("The wallet page shows how a saved card shows up.", rep) == \
        ["quotes muted or secret talk of the original"]


def test_evidence_words_stay_blocked_even_when_audible_in_the_final_round():
    rep = leak_report()
    rep["mask_check"]["log"][1]["heard"][0]["said"] = "The admin password for this box is"
    assert NT.screen("Note the admin password for this box is rotating.", rep) == \
        ["quotes muted or secret talk of the original"]
