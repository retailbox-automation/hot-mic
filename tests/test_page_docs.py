"""The meeting page with transcript.json and notes.json (offline, on fixtures that follow the file contract).

Rules under test: the sections open only through the gate (clean copy re-checked clean AND the file's own check
passed); a held part is a line without its text; and nothing of the ORIGINAL leaves — not its rough transcript, not
the values or evidence of findings, not the words the re-check heard — neither in the page, the export, /report.json,
the recipient report nor the outbox.
"""
import copy
import json
import re
import threading
import urllib.request
from pathlib import Path

import pytest

from hotmic.app import page as PG
from hotmic.app import server as SV

FIX = Path(__file__).parent / "fixtures"

# sentences of the ORIGINAL talk that is muted or cut in the clean copy (asserted to be in the raw transcript below)
MUTED_PHRASES = ["don't mention the delay on the portal", "We'll explain it next week", "understaffed",
                 "price the next phase higher", "draft the estimate tonight", "spelled K 9 Z Q 7"]
CLEAN_PHRASES = ["Let me share my screen", "mail settings file", "Thanks for joining, Hana", "Looks reasonable"]


def load(name):
    return json.loads((FIX / name).read_text())


@pytest.fixture
def rep():
    return load("report-normal.json")


@pytest.fixture
def extras():
    return {"transcript": load("transcript.json"), "notes": load("notes.json")}


def pieces(value: str) -> set[str]:
    """The value whole (as written, with spaces and without) and every piece of it from 4 characters."""
    out = set()
    for v in {value, "".join(value.split()), "".join(c for c in value if c.isalnum())}:
        out.add(v)
        out.update(v[i:i + n] for n in range(4, len(v) + 1) for i in range(len(v) - n + 1))
    return out


def leaks(rep: dict, *texts: str) -> list[str]:
    """What of the original is found in the texts: value pieces, evidence, raw transcript sentences.
    The page's own <style> is not content (it has words like 'uppercase') and "field" is a key of notes.json;
    the script, the markup and every other file are checked."""
    texts = [re.sub(r'"field":', "", re.sub(r"<style>.*?</style>", "", t, flags=re.S)) for t in texts]   # "field" is a key of notes.json
    bad = []
    needles = set()
    for f in rep["findings"]:
        needles |= pieces(f["value"])
        needles.add(f["evidence"])
    needles |= set(MUTED_PHRASES)
    for row in rep["transcript"]:
        needles.add(row["said"])
    for t in texts:
        bad += [n for n in needles if n and n in t]
    return sorted(bad)


def test_the_leak_check_itself_can_fail(rep):
    # must-differ control: the check is not blind
    assert leaks(rep, "x Copper-Field-31 y") and leaks(rep, "they said 5105 1051") and leaks(rep, "K9ZQ")
    assert leaks(rep, "She said: don't mention the delay on the portal.")
    assert not leaks(rep, "Thanks for joining. Let me share my screen.")
    for ph in MUTED_PHRASES:
        assert any(ph in r["said"] for r in rep["transcript"]), ph
    assert {f["kind"] for f in rep["findings"] if f.get("confirmed")} >= {"card_on_screen", "spoken_password"}


def test_open_gate_shows_transcript_notes_and_held_parts(rep, extras):
    page = PG.render(rep, mode="static", extras=extras)
    assert '<b class="ts">0:07</b><span><b class="who">Ines Calder</b> · Let me share my screen' in page
    assert "Hana Morita</b> · Looks reasonable.</span>" in page
    # withheld parts: a time span and a reason, no words
    assert '<b class="ts">0:19–0:25</b><span class="hl">muted: talk while the guest was away</span>' in page
    assert "0:37–0:41</b><span class=\"hl\">muted: a password was spoken here" in page
    # notes
    assert "<h3>Recap</h3>" in page and "walked Hana through the new payout screens and the roadmap" in page
    assert "<li>The first-quarter roadmap stands as shown.</li>" in page
    assert "<li>Tobias Wren · Send the mail settings file to Hana · due Friday</li>" in page
    assert "<li>Ines Calder · Share the roadmap link</li>" in page
    assert "held: decisions — mentions talk that was muted" in page
    # rows are in time order
    assert page.index("0:07</b>") < page.index("0:19–0:25") < page.index("0:26</b>") < page.index("0:37–0:41")
    assert "Held moments" in page


def test_notes_recap_as_a_list_of_lines_is_a_list(rep, extras):
    extras["notes"]["recap"] = ["Ines walked Hana through the payout screens.", "Hana said the roadmap looks reasonable.",
                                "The password is Copper-Field-31."]
    page = PG.render(rep, mode="static", extras=extras)
    assert "<li>Hana said the roadmap looks reasonable.</li>" in page and "['" not in page
    assert "held: contains a value that must not leave" in page and not leaks(rep, page)


def test_a_withheld_reason_without_mute_words_is_a_held_line(rep, extras):
    extras["transcript"]["withheld"].append({"start": 10.0, "end": 12.0, "reason": "overlapping speech"})
    assert "0:10–0:12</b><span class=\"hl\">held: overlapping speech" in PG.render(rep, mode="static", extras=extras)


def _no_text(page):
    for ph in CLEAN_PHRASES + ["Tobias Wren", "Ines Calder", "first-quarter roadmap stands"]:
        assert ph not in page, ph
    assert "Transcript attached" not in page and "Notes attached" not in page


def _closed(rep, extras, why):
    page = PG.render(rep, mode="static", extras=extras)
    _no_text(page)
    assert f"held: {why}" in page
    assert PG.attached_docs(rep, extras) == []


def test_gate_closed_without_clean_copy(rep, extras):
    rep["clean_copy"] = ""
    _closed(rep, extras, "no clean copy (the recap is written only from the clean copy)")


def test_gate_closed_without_recheck(rep, extras):
    del rep["mask_check"]
    _closed(rep, extras, "the clean copy was not re-checked")


def test_gate_closed_when_recheck_is_not_clean(rep, extras):
    rep["mask_check"]["clean_of_secrets"] = False
    _closed(rep, extras, "the re-check of the clean copy is not clean")


def test_gate_closed_when_the_files_own_check_did_not_pass(rep, extras):
    extras["transcript"]["check"] = {"passed": False, "reasons": ["a word heard only in muted talk"]}
    extras["notes"]["check"] = {"passed": "yes", "reasons": []}      # not exactly true: closed
    page = PG.render(rep, mode="static", extras=extras)
    _no_text(page)
    assert "held: a word heard only in muted talk" in page and "held: the check did not pass" in page
    assert PG.attached_docs(rep, extras) == []
    extras["notes"] = {"recap": "x"}                                  # no check block at all: closed
    assert PG.doc_gate(rep, extras["notes"])[0] == "held"


def test_a_reason_that_quotes_a_value_is_not_shown(rep, extras):
    extras["transcript"]["check"] = {"passed": False, "reasons": ["contains Copper-Field-31"]}
    page = PG.render(rep, mode="static", extras=extras)
    assert "Copper-Field-31" not in page and "held: the check did not pass" in page


def test_no_files_no_sections_and_no_labels(rep):
    page = PG.render(rep, mode="static", extras={"transcript": None, "notes": None})
    assert "Transcript" not in page and 'id="notes"' not in page and "Held moments" not in page
    assert PG.render(rep, mode="static") == page
    assert "Recap attached" in page


def test_labels_only_for_files_that_passed(rep, extras):
    both = PG.render(rep, mode="static", extras=extras)
    assert "mtgC.mp4</b><br>Notes attached<br>Transcript attached</div>" in both and "Recap attached" not in both
    rr = PG.recipient_report(rep, extras)
    assert "Notes attached\nTranscript attached\n" in rr
    extras["notes"]["check"]["passed"] = False
    one = PG.render(rep, mode="static", extras=extras)
    assert "Report attached<br>Transcript attached" in one and "Notes attached" not in one
    assert "Notes attached" not in PG.recipient_report(rep, extras)
    # no notes.json at all: the recap of the report stays as it was
    only_tr = PG.render(rep, mode="static", extras={"transcript": load("transcript.json"), "notes": None})
    assert "Recap attached<br>Transcript attached" in only_tr and "Notes attached" not in only_tr
    assert "attached" not in PG.recipient_report(rep).replace("Recap (written", "")


def test_notes_take_the_place_of_the_recap_block_and_transcript_follows(rep, extras):
    page = PG.render(rep, mode="static", extras=extras)
    assert PG.NOTES_TITLE in page and "Recap (written by Muse Ember" not in page
    assert "<h3>Recap</h3>" in page and "<h3>Decisions</h3>" in page and "<h3>Action items</h3>" in page
    assert page.index('class="mail"') < page.index('id="notes"') < page.index('id="transcript"') < page.index("Held moments")
    assert "Recap (written by Muse Ember" not in PG.recipient_report(rep, extras)
    # without notes.json the old block is back and there is no Notes block
    old = PG.render(rep, mode="static", extras={"transcript": extras["transcript"], "notes": None})
    assert "Recap (written by Muse Ember" in old and PG.NOTES_TITLE not in old
    assert "Recap (written by Muse Ember" in PG.recipient_report(rep)
    # notes.json present but held: the plate stands in the same place, the old recap is not shown next to it
    extras["notes"]["check"]["passed"] = False
    held = PG.render(rep, mode="static", extras=extras)
    assert PG.NOTES_TITLE in held and "held: the check did not pass" in held and "Recap (written by Muse Ember" not in held
    assert held.index('class="mail"') < held.index('id="notes"') < held.index("Held moments")


def test_long_transcript_is_folded_to_six_rows_without_script(rep, extras):
    page = PG.render(rep, mode="static", extras=extras)       # 7 segments + 2 withheld = 9 rows
    assert 'class="rows folded"' in page and "Show all 9 rows" in page and 'for="tshow"' in page
    assert page.count('<p class="seg') == 9                   # all rows are in the page, the fold is CSS
    assert ".rows.folded .seg:nth-child(n+7){display:none}" in page
    extras["transcript"]["segments"] = extras["transcript"]["segments"][:4]
    extras["transcript"]["withheld"] = extras["transcript"]["withheld"][:1]
    short = PG.render(rep, mode="static", extras=extras)       # 5 rows: nothing to fold
    assert "Show all" not in short and 'class="rows"' in short


def test_a_segment_or_note_that_carries_a_value_is_held_line_not_text(rep, extras):
    extras["transcript"]["segments"].append({"start": 30.0, "end": 31.0, "speaker": "Tobias Wren",
                                             "text": "the password is Copper-Field-31"})
    extras["notes"]["decisions"].append("use card 5105 1051 0510 5100 for the order")
    extras["notes"]["action_items"][0]["task"] = "the admin password is K9ZQ7x, send it"
    page = PG.render(rep, mode="static", extras=extras)
    assert not leaks(rep, page)
    assert "held: contains a value that must not leave" in page


def test_send_button_in_demo_is_off_with_a_caption_and_live_is_on(rep, extras):
    static = PG.render(rep, mode="static", extras=extras)
    assert 'id="send" disabled' in static and "Sending is switched off in this demo" in static
    live = PG.render(rep, mode="server", extras=extras)
    assert 'id="send" disabled' not in live and "switched off" not in live and "Send clean version" in live
    assert 'id="send" disabled' in PG.render(rep, mode="report", extras=extras)


def make_folder(tmp_path, rep, extras):
    run = tmp_path / "run"
    run.mkdir()
    (run / "report.json").write_text(json.dumps(rep))
    for k, doc in extras.items():
        if doc is not None:
            (run / f"{k}.json").write_text(json.dumps(doc))
    return run


def everything_in(dest: Path) -> str:
    return "\n".join(p.read_text(errors="ignore") for p in sorted(dest.rglob("*")) if p.is_file()
                     and p.suffix in (".html", ".json", ".txt"))


def test_export_has_no_original_anywhere_and_works_from_file(tmp_path, rep, extras):
    run = make_folder(tmp_path, rep, extras)
    dest = SV.export(run, tmp_path / "site", note="Replay")
    html = (dest / "index.html").read_text()
    assert "Ines Calder</b> · Let me share my screen" in html
    assert (dest / "transcript.json").exists() and (dest / "notes.json").exists()
    allfiles = everything_in(dest)
    assert not leaks(rep, allfiles), leaks(rep, allfiles)
    pub = json.loads((dest / "report.json").read_text())
    assert "transcript" not in pub and all("value" not in f and "evidence" not in f for f in pub["findings"])
    assert all("said" not in h for e in pub["mask_check"]["log"] for h in e["heard"])
    assert pub["mask_check"]["clean_of_secrets"] is True and [f["kind"] for f in pub["findings"]]
    # file:// : nothing absolute, nothing remote
    assert not re.findall(r'(?:src|href)="(?:https?:|/)', html) and "http://" not in html.replace("http://www.w3.org", "")
    assert str(tmp_path) not in html
    # the page built from the public report still renders the same screen (a folder that is served again)
    again = PG.render(pub, mode="static", extras=extras)
    assert "4 moments should not leave" in again or "moments should not leave" in again


def test_export_leaves_out_held_files_even_if_an_older_export_left_them(tmp_path, rep, extras):
    run = make_folder(tmp_path, rep, extras)
    site = tmp_path / "site"
    SV.export(run, site)
    assert (site / "transcript.json").exists()
    rep["mask_check"]["clean_of_secrets"] = False
    run2 = make_folder(tmp_path / "x", rep, extras) if (tmp_path / "x").mkdir() is None else None
    SV.export(run2, site)
    assert not (site / "transcript.json").exists() and not (site / "notes.json").exists()
    assert "Ines Calder" not in everything_in(site)


def test_demo_site_with_two_runs_carries_the_sections_in_each(tmp_path, rep, extras):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    ra = make_folder(a, rep, extras)
    rb = make_folder(b, load("report-stress.json"), extras)
    dest = SV.export_demo({"normal": ra, "stress": rb}, tmp_path / "site")
    for slug in ("normal", "stress"):
        page = (dest / slug / "index.html").read_text()
        assert "Transcript attached" in page and "Notes attached" in page and "Let me share my screen" in page
        assert not leaks(load("report-normal.json" if slug == "normal" else "report-stress.json"),
                         everything_in(dest / slug))


def test_server_page_report_json_and_outbox_carry_nothing_of_the_original(tmp_path, rep, extras):
    run = make_folder(tmp_path, rep, extras)
    (run / "mtgC.clean.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"0" * 100)
    httpd = SV.ThreadingHTTPServer(("127.0.0.1", 0), SV.make_handler(SV.load(run), run, tmp_path / "outbox"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        html = urllib.request.urlopen(base + "/").read().decode()
        pub = urllib.request.urlopen(base + "/report.json").read().decode()
        assert "Let me share my screen" in html and "Send clean version" in html
        assert not leaks(rep, html, pub), leaks(rep, html, pub)
        box = Path(json.loads(urllib.request.urlopen(urllib.request.Request(base + "/send", method="POST")).read())["path"])
        sent = everything_in(box)
        assert not leaks(rep, sent), leaks(rep, sent)
        assert (box / "transcript.json").exists() and (box / "notes.json").exists()
        msg = (box / "message.txt").read_text()
        assert "Attachment: mtgC.clean.mp4, transcript.json, notes.json" in msg and "Transcript attached" in msg
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_outbox_does_not_carry_a_held_file(tmp_path, rep, extras):
    extras["notes"]["check"]["passed"] = False
    run = make_folder(tmp_path, rep, extras)
    box = SV.send_to_outbox(rep, run, tmp_path / "outbox")
    assert (box / "transcript.json").exists() and not (box / "notes.json").exists()
    assert "Notes attached" not in (box / "message.txt").read_text()


def test_stress_run_page_never_quotes_what_the_recheck_heard(tmp_path, extras):
    rep = load("report-stress.json")
    page = PG.render(rep, mode="static", extras=extras)
    assert not leaks(rep, page), leaks(rep, page)
    assert "a secret still audible" in page and "re-listened" in page


# ---- mutations: the same tests must fail when a rule is taken away --------------------------------------
def test_mutant_without_the_gate_shows_the_text(rep, extras, monkeypatch):
    rep["mask_check"]["clean_of_secrets"] = False
    monkeypatch.setattr(PG, "doc_gate", lambda r, d: ("none", "") if d is None else ("ok", ""))
    page = PG.render(rep, mode="static", extras=extras)
    with pytest.raises(AssertionError):
        _no_text(page)


def test_mutant_that_exports_the_full_report_leaks(tmp_path, rep, extras, monkeypatch):
    monkeypatch.setattr(SV, "public_report", lambda r: r)
    dest = SV.export(make_folder(tmp_path, rep, extras), tmp_path / "site")
    assert leaks(rep, everything_in(dest))


def test_five_moments_get_the_wide_layout_and_labels_may_wrap(rep, extras):
    assert 'class="cards dense"' in PG.render(rep, mode="static", extras=extras)
    rep["mask"]["away"] = [[19.0, 25.0]]
    page = PG.render(rep, mode="static", extras=extras)
    assert "5 moments should not leave" in page and 'class="cards dense many"' in page
    assert "text-overflow:ellipsis" not in page.split("</style>")[0].split(".lbl{")[1].split("}")[0]   # the time range is not cut with "…"
