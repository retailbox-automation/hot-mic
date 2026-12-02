"""The leak check of an export (hotmic/leakcheck.py): the refined rule, on the fixtures of the page tests.

Letter pieces leak at a word edge and not strictly inside a word; digits have their own, stricter rule; whole value,
evidence, rough transcript lines and what the re-check heard leak anywhere; excluded matches are listed, not swallowed.
Offline, no ffmpeg.
"""
import json
import re
from pathlib import Path

import pytest

from hotmic import __main__ as CLI
from hotmic import leakcheck as LC
from hotmic.app import server as SV

from test_page_docs import everything_in, leaks as old_leaks, make_folder

FIX = Path(__file__).parent / "fixtures"
PW = "Copper-Field-31"
CARD = "5105 1051 0510 5100"


@pytest.fixture
def rep():
    return json.loads((FIX / "report-normal.json").read_text())


@pytest.fixture
def extras():
    return {"transcript": json.loads((FIX / "transcript.json").read_text()),
            "notes": json.loads((FIX / "notes.json").read_text())}


def run(text, rep, name="p.html"):
    return LC.check({name: text}, rep)


def whys(res):
    return [(e["match"], e["why"]) for e in res["excluded"]]


def test_fixture_values_are_what_these_tests_assume(rep):
    vals = {f["kind"]: f["value"] for f in rep["findings"]}
    assert vals["password_on_screen"] == PW and vals["card_on_screen"] == CARD


# ---- letters: a word edge leaks, the inside of a long word does not ---------------------------------------
def test_dropped_is_excluded_not_a_leak(rep):
    res = run("<p>The guest dropped off at 0:19.</p>", rep)
    assert res["leaks"] == []
    assert ("oppe", "inside a word") in whys(res)
    ex = [e for e in res["excluded"] if e["match"] == "oppe"][0]
    assert ex["file"] == "p.html" and ex["pos"] == len("<p>The guest dr")             # a place, not just a word
    assert ex["context"] == "<p>The guest dr[oppe]d off at 0:19.</p>"
    long = run("x" * 40 + "dropped" + "y" * 40, rep)["excluded"][0]["context"]
    assert long == "x" * 18 + "dr[oppe]d" + "y" * 19                                  # 20 characters on each side


def test_copper_as_a_word_and_a_word_that_starts_with_it_are_leaks(rep):
    assert run("they set Copper as the name", rep)["leaks"]
    assert run("<b>Copper</b>", rep)["leaks"]
    assert run("a Coppelia show", rep)["leaks"]                     # "Copp" touches the start of the word
    assert run("a Whitecopper show", rep)["leaks"]                  # "copper" touches the end of the word
    assert not run("the tractor dropped", rep)["leaks"]


def test_a_value_piece_with_digits_follows_the_same_boundary_rule(rep):
    assert run("code K9ZQ is wrong", rep)["leaks"]                  # "K9ZQ": a word of its own
    res = run("aK9ZQb", rep)                                        # strictly inside a word
    assert not res["leaks"] and ("k9zq", "inside a word") in [(m.lower(), w) for m, w in whys(res)]


# ---- digits ---------------------------------------------------------------------------------------------
def test_five_digits_of_the_card_inside_a_long_number_leak(rep):
    res = run("order 7751051099 shipped", rep)
    assert res["leaks"] and "digit-run" in res["leaks"][0]["rules"]
    assert run("the number 5105 1051 was read", rep)["leaks"]       # spaces do not hide it
    assert run("5105-1051-0510", rep)["leaks"]


def test_four_digits_need_a_label_word_nearby(rep):
    res = run("card ending 5100", rep)
    assert res["leaks"] and "digits-with-label" in res["leaks"][0]["rules"]
    assert run("5100 is the pin", rep)["leaks"]                     # a label after the number counts too
    res = run("the meeting room 5100 is on level 5", rep)
    assert not res["leaks"] and whys(res) == [("5100", "no label nearby")]


def test_the_label_window_is_30_characters(rep):
    near = "card" + " " * 26 + "5100"                              # 26 characters between the label and the number
    far = "card" + " " * 31 + "5100"
    assert run(near, rep)["leaks"] and not run(far, rep)["leaks"]


def test_four_digits_inside_a_longer_number_are_not_standalone(rep):
    res = run("account 85100 in the list", rep)                     # 4 digits of the card inside a 5-digit number
    assert not res["leaks"] and whys(res) == [("5100", "not standalone")]


def test_frame_size_is_not_a_leak(rep):
    rep = dict(rep, findings=[{"kind": "card_on_screen", "value": "4929 720113 4412", "evidence": "x"}])
    assert run('"frame": [1280, 720]', rep)["leaks"] == []
    assert run("1280, 720", rep)["leaks"] == []
    assert run("card 1280, 720", rep)["leaks"] == []
    assert run("card 7201", rep)["leaks"]                           # control: 4 digits of the same card, labelled


# ---- must-differ: the whole value, the evidence, a rough line, what the re-check heard ----------------------
def test_value_evidence_rough_line_and_heard_words_leak(rep):
    f_pw = [f for f in rep["findings"] if f["kind"] == "password_on_screen"][0]
    assert run(f"x {PW} y", rep)["leaks"] and run("x copper-field-31 y", rep)["leaks"]
    assert run("x CopperField31 y", rep)["leaks"]
    assert run(f_pw["evidence"], rep)["leaks"]
    assert run(f"before {rep['transcript'][0]['said']} after", rep)["leaks"]
    assert run("before " + rep["transcript"][0]["said"].replace(" ", "\n  ") + " after", rep)["leaks"]
    heard = {"round": 0, "heard": [{"span": [0, 1], "said": "a rough line the re-check heard here", "values": ["Zx9Wq"]}]}
    rep2 = dict(rep, mask_check={"log": [heard]})
    assert run("so a rough line the re-check heard here ok", rep2)["leaks"]
    assert run("the value Zx9Wq", rep2)["leaks"]
    assert not run("nothing of it", rep2)["leaks"]


def seen_rep(rep, readable):
    log = {"round": 1, "heard": [], "seen": [{"t": 36.5, "readable": readable, "usd": 0.0, "frame": "f.jpg"}]}
    return dict(rep, findings=[], transcript=[], mask_check={"log": [log]})


def test_what_the_recheck_read_on_the_screen_leaks_wherever_it_stands(rep):
    rp = seen_rep(rep, ["Plumtree-Orbit-77", "xRfiCYEXAMPLEKEY"])
    res = LC.check({"index.html": "<p>ok</p>", "report.json": '{"a": "plumtree-orbit-77"}'}, rp)
    assert [lk["file"] for lk in res["leaks"]] == ["report.json"]
    assert res["leaks"][0]["sources"] == ["seen-readable:1.0"]
    assert LC.check({"x.txt": "the tail ...xRfiCYEXAMPLEKEY"}, rp)["leaks"]       # as written
    assert LC.check({"x.txt": "only EXAMPLEKEY is left"}, rp)["leaks"]            # a partial read: a piece at a word edge
    assert not LC.check({"x.txt": "the guest dropped; a sunny day"}, rp)["leaks"]       # control: nothing of it
    assert not LC.check({"x.txt": "a Plumtree-Orbit-77"}, seen_rep(rep, []))["leaks"]     # nothing read, nothing to find
    out = json.dumps(res) + LC.format_result(res, Path("/x/e"), Path("/x/r.json"), ["report.json"])
    assert "plumtree" not in out.lower()


def test_a_phrase_written_with_html_entities_is_found(rep):
    line = [r["said"] for r in rep["transcript"] if "'" in r["said"]][0]
    assert run(line.replace("'", "&#x27;"), rep)["leaks"]


def test_style_and_the_field_key_are_not_content(rep):
    page = "<style>.a{color:field} .b::after{content:'Copper'}</style><p>ok</p>"
    assert run(page, rep)["leaks"] == []
    assert run(page + "<p>Field</p>", rep)["leaks"]
    assert run('{"field": "recap"}', rep)["leaks"] == []


def test_the_check_is_not_blind_and_not_everything_is_a_leak(rep):
    assert not run("Thanks for joining. Let me share my screen.", rep)["leaks"]
    for t in ("x Copper-Field-31 y", "they said 5105 1051", "K9ZQ"):
        assert run(t, rep)["leaks"], t
        assert old_leaks(rep, t), t                                  # the strict check of the page tests agrees


def test_the_result_never_carries_a_secret(rep):
    text = f"the password is {PW}, card {CARD}, spoken K9ZQ7x. " + rep["transcript"][0]["said"]
    res = run(text, rep)
    assert len(res["leaks"]) >= 3
    out = json.dumps(res) + LC.format_result(res, Path("/x/exp"), Path("/x/r/report.json"), ["p.html"])
    flat = re.sub(r"[^a-z0-9]", "", out.lower())
    for f in rep["findings"]:
        v = re.sub(r"[^a-z0-9]", "", f["value"].lower())
        assert v not in flat
        assert not [v[i:i + 4] for i in range(len(v) - 3) if v[i:i + 4] in flat], f["kind"]
    assert rep["transcript"][0]["said"] not in out


# ---- the folder and the CLI ---------------------------------------------------------------------------------
def test_cli_writes_the_list_and_exits_1_on_a_leak(tmp_path, rep, capsys):
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text(f"<p>The guest dropped.</p><p>the password {PW}</p>")
    (site / "a.json").write_text('{"w": "ok"}')
    (site / "pic.jpg").write_bytes(b"Copper-Field-31")                 # not a text file: not read
    rp = tmp_path / "report.json"
    rp.write_text(json.dumps(rep))
    assert CLI.main(["leak-check", str(site), "--report", str(rp)]) == 1
    txt = (site / "leak-check.txt").read_text()
    assert txt.startswith("leak-check of site") and "leaks: 1" in txt and "LEAK  index.html:" in txt
    assert "«oppe»" in txt and "not a leak: inside a word" in txt
    assert PW not in txt and "Copper-Field" not in txt and "copperfield" not in txt.lower()
    assert "pic.jpg" not in txt
    assert CLI.main(["leak-check", str(site), "--report", str(rp)]) == 1       # its own list is not read again
    assert (site / "leak-check.txt").read_text() == txt


def test_cli_exit_0_on_a_clean_folder_and_out_path(tmp_path, rep, capsys):
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<p>The guest dropped off.</p>")
    rp = tmp_path / "report.json"
    rp.write_text(json.dumps(rep))
    out = tmp_path / "elsewhere.txt"
    assert CLI.main(["leak-check", str(site), "--report", str(rp), "--out", str(out)]) == 0
    assert "leaks: 0" in out.read_text() and not (site / "leak-check.txt").exists()
    assert "no leak found" in capsys.readouterr().out


def test_the_export_of_the_fixtures_is_clean_by_the_new_rule(tmp_path, rep, extras):
    dest = SV.export(make_folder(tmp_path, rep, extras), tmp_path / "site")
    texts = {k: v.replace('"field":', "") for k, v in LC.read_folder(dest).items()}
    assert {"index.html", "report.json"} <= set(texts)
    res = LC.check(texts, rep)
    assert res["leaks"] == [], res["leaks"]
    assert not old_leaks(rep, everything_in(dest))                  # and by the strict check of the page tests


# ---- mutations: the same tests must fail when a rule is taken away ------------------------------------------
def test_mutant_that_exports_the_full_report_is_caught(tmp_path, rep, extras, monkeypatch):
    monkeypatch.setattr(SV, "public_report", lambda r: r)
    dest = SV.export(make_folder(tmp_path, rep, extras), tmp_path / "site")
    res = LC.check(LC.read_folder(dest), rep)
    assert res["leaks"]
    assert {"value", "phrase"} <= {r for lk in res["leaks"] for r in lk["rules"]}
    assert {lk["file"] for lk in res["leaks"]} >= {"report.json"}


def test_mutant_without_the_word_boundary_rule_calls_dropped_a_leak(rep, monkeypatch):
    monkeypatch.setattr(LC, "touches_word_boundary", lambda text, i, j: True)
    assert run("<p>The guest dropped off.</p>", rep)["leaks"]       # test_dropped_is_excluded_not_a_leak fails on this
    monkeypatch.setattr(LC, "touches_word_boundary", lambda text, i, j: False)
    assert not run("a Coppelia show", rep)["leaks"]                 # and the other way round: a leak slips through
