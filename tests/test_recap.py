"""Offline tests for the client recap (hotmic/recap.py): Ember is replaced, no network, no ffmpeg."""
import json
from types import SimpleNamespace

import pytest

from conftest import chat_ok
from hotmic import __main__ as CLI
from hotmic import recap as RC
from hotmic.app import page as PG
from test_app import sample_report

CLEAN = ["We reviewed the new checkout design with Northgate Labs.",
         "The wallet page and the saved-card view were walked through.",
         "The team agreed to keep the current mail settings for now.",
         "Next step: Northgate sends feedback on the checkout flow this week."]


class FakeEmber:
    def __init__(self, lines):
        self.lines, self.calls = lines, []

    def chat(self, parts, **kw):
        self.calls.append({"parts": parts, **kw})
        return SimpleNamespace(data={"lines": self.lines}, usd=0.0021, call_id="call-1")


def run(lines, tmp_path, rep=None):
    rep = rep or sample_report()
    clean = tmp_path / rep["clean_copy"]
    clean.write_bytes(b"\x00" * 64)
    ember = FakeEmber(lines)
    return RC.write(ember, clean, rep), ember


@pytest.mark.parametrize("bad, why", [
    ("The test card 5105 1051 0510 5100 was shown on screen.", "value of a finding"),             # finding value, digits
    ("A card four one one one one one one one one one one one one one one one was read out.", "Luhn"),
    ("The admin password is Copper-Field-31 for the staging box.", "value of a finding"),          # finding value, string
    ("They said the admin password is spelled K 9 Z Q 7.", "value of a finding"),                  # spaced letters
    ("The new Wi-Fi password is Harbor-Blue-88.", "password"),                                    # not a finding, still a value
    ("Use PIN 4471 at the door.", "password"),
    ("The deploy key AKIAIOSFODNN7EXAMPLE goes into the vault.", "key format"),
    ("Paste sk_live_4eC39HqLyjWDarjtT1zdp7dc into the settings.", "key format"),
])
def test_recap_with_a_secret_is_withheld(tmp_path, bad, why):
    out, ember = run(CLEAN[:3] + [bad], tmp_path)
    assert out["attached"] is False and out["lines"] == [] and any(why in r for r in out["withheld"])
    rep = {**sample_report(), "recap": out}
    assert RC.attached(rep) == [] and RC.withheld_line(rep).startswith("recap withheld: ")
    page, note = PG.render(rep, mode="static"), PG.recipient_report(rep)
    assert "Report attached" in page and "Recap attached" not in page and "Recap draft attached" not in page
    assert "Recap (written by Muse Ember" not in page and "Recap (written by Muse Ember" not in note
    assert bad not in page and bad not in note and bad not in json.dumps(rep)


def test_each_rule_alone_catches_what_only_it_can():
    rep = sample_report()
    assert RC.screen("The test card 5105105105105100 was shown.", rep)[0].startswith("contains the value of a finding")
    assert RC.screen("Card 4111 1111 1111 1111 came up.", {"findings": []}) == ["contains a 13–19 digit number that passes Luhn"]
    assert RC.screen("The Wi-Fi password is Harbor-Blue-88.", {"findings": []}) == \
        ["contains a password/passcode/PIN word with a value after it"]
    assert RC.screen("Token ghp_abcdefghijklmnopqrstuvwxyz0123456789 was pasted.", {"findings": []}) == \
        ["contains a known key format"]
    assert RC.screen("They spelled K9ZQ7 twice.", rep) == ["contains the value of a finding (spoken_password)"]


def test_clean_recap_is_attached_everywhere(tmp_path):
    out, ember = run(CLEAN, tmp_path)
    assert out["attached"] is True and out["lines"] == CLEAN and out["withheld"] == [] and out["usd"] == 0.0021
    call = ember.calls[0]
    assert [p.kind for p in call["parts"]] == ["text", "video"] and call["schema"] is RC.SCHEMA
    assert call["temperature"] == 0 and "reasoning_effort" not in call            # the client's default, as elsewhere
    rep = {**sample_report(), "recap": out}
    page, note = PG.render(rep, mode="static"), PG.recipient_report(rep)
    assert "Recap attached" in page and "Report attached" not in page and "Recap draft attached" not in page
    assert "Recap (written by Muse Ember from the clean copy)" in page and CLEAN[3] in page
    assert note.startswith("Recap (written by Muse Ember from the clean copy):\n\n- " + CLEAN[0])
    assert note.index(CLEAN[3]) < note.index("This recording was checked by Hot Mic")      # recap above the mask log


def test_harmless_password_mentions_do_not_withhold():
    for line in ("A password was read aloud and muted in the clean copy.", "The team will rotate the admin password.",
                 "Password reset emails go out on Monday.", "They agreed on a PIN policy for kiosks."):
        assert RC.screen(line, sample_report()) == [], line


def test_no_recap_means_report_attached_and_old_runs_unchanged():
    rep = sample_report()
    page = PG.render(rep, mode="report")
    assert "Report attached" in page and "Recap attached" not in page and "Recap draft attached" not in page
    assert PG.recipient_report(rep).startswith("This recording was checked by Hot Mic")


@pytest.mark.parametrize("change, why", [
    ({"clean_copy": None}, "no clean copy"),
    ({"mask_check": None}, "not re-checked"),
    ({"mask_check": {"clean_of_secrets": False, "log": []}}, "not clean"),
])
def test_no_call_before_a_clean_rechecked_copy(tmp_path, change, why):
    rep = {**sample_report(), **change}
    clean = tmp_path / "mtgC.clean.mp4"
    clean.write_bytes(b"0")
    ember = FakeEmber(CLEAN)
    out = RC.write(ember, clean, rep)
    assert ember.calls == [] and out["attached"] is False and why in out["withheld"][0]


def test_wrong_line_count_is_withheld(tmp_path):
    out, _ = run(CLEAN[:2], tmp_path)
    assert out["attached"] is False and "2 lines instead of 4–6" in out["withheld"]


def test_real_client_body_offline(tmp_path, make_client, api):
    api.add("/chat/completions", body=chat_ok(json.dumps({"lines": CLEAN}), prompt=15000, completion=120))
    rep = sample_report()
    clean = tmp_path / "mtgC.clean.mp4"
    clean.write_bytes(b"\x00" * 128)
    out = RC.write(make_client(lane="ct0212-recap", budget="0.10"), clean, rep)
    body = api.calls[-1]["body"]
    assert out["attached"] is True and out["usd"] > 0
    assert body["response_format"]["json_schema"]["name"] == "hot_mic_recap"
    assert body["messages"][0]["content"][1]["type"] == "video_url" and body["reasoning_effort"] == "minimal"


def test_cli_recap_updates_a_finished_folder(tmp_path, monkeypatch):
    rep = sample_report()
    folder = tmp_path / "run"
    folder.mkdir()
    (folder / "report.json").write_text(json.dumps(rep))
    (folder / "report.html").write_text("old")
    (folder / rep["clean_copy"]).write_bytes(b"0")
    monkeypatch.setattr("ember_core.EmberClient", lambda **kw: FakeEmber(CLEAN))
    assert CLI.main(["recap", str(folder / rep["clean_copy"]), "--report", str(folder / "report.json")]) == 0
    got = json.loads((folder / "report.json").read_text())
    assert got["recap"]["attached"] is True
    assert (folder / "recipient-report.txt").read_text().startswith("Recap (written by Muse Ember")
    assert "Recap attached" in (folder / "report.html").read_text()


def test_check_recap_flag_off_by_default_and_on_when_asked(tmp_path, monkeypatch):
    from hotmic.app import check as CK
    from test_app import _fake_grab
    monkeypatch.setattr(CK.S, "scan", lambda path, out_dir, **kw: sample_report())
    monkeypatch.setattr(CK.FR, "ffmpeg_grab", lambda *a, **k: _fake_grab)
    monkeypatch.setattr(CK.shutil, "which", lambda b: "/usr/bin/" + b)
    rec = tmp_path / "mtgC.mp4"
    rec.write_bytes(b"0")
    ember = FakeEmber(CLEAN)
    rep = CK.check(rec, tmp_path / "a", ember=ember, echo=lambda *_: None)
    assert "recap" not in rep and ember.calls == []
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "mtgC.clean.mp4").write_bytes(b"0")
    rep = CK.check(rec, tmp_path / "b", ember=ember, echo=lambda *_: None, recap=True)
    assert rep["recap"]["attached"] is True and len(ember.calls) == 1
    assert rep["total_usd"] == pytest.approx(0.0041 + 0.001 + 0.0021)
    assert "Recap attached" in (tmp_path / "b" / "report.html").read_text()


def test_prompt_keeps_host_only_asides_out():
    assert "while a guest has" in RC.PROMPT and "don't mention" in RC.PROMPT and "card number" in RC.PROMPT
