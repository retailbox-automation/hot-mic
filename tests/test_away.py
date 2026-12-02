"""Offline tests: hosts' talk while the external guest was away (left, then rejoined) is muted in the clean copy.
A mask action from the participant timeline, not a finding. No network, no ffmpeg."""
import json
from pathlib import Path

import pytest

from hotmic import mask as M
from hotmic import recap as RC
from hotmic import scan as S
from hotmic.app import page as PG
from hotmic.detect import Detection
from hotmic.verify import away_windows, last_external_exit
from test_app import sample_report

DEMO = Path(__file__).resolve().parent / "fixtures" / "demo-normal-report.json"   # full report of the demo Normal run (hotmic/demo ships the trimmed export)


def tl(*rows):
    return [{"t": t, "event": ev, "name": n, "external": ext} for t, ev, n, ext in rows]


MTGC = tl((0.0, "present", "ines calder", False), (0.0, "present", "hana morita", True),
          (19.0, "left", "hana morita", True), (25.0, "joined", "hana morita", True),
          (44.0, "left", "hana morita", True))


def test_guest_leaves_and_rejoins_opens_one_window():
    assert away_windows(MTGC) == [(19.0, 25.0, "hana morita")]


def test_final_exit_is_the_cut_not_an_extra_mute():
    rows = tl((0.0, "present", "hana morita", True), (44.0, "left", "hana morita", True))
    assert away_windows(rows) == []
    mp = M.plan([], 44.0, 57.25, 1280, 720, away=away_windows(rows))
    assert mp.mute == [] and mp.away == [] and mp.cut_at == 44.0


def test_internal_participant_leaving_and_rejoining_does_nothing():
    rows = tl((0.0, "present", "hana morita", True), (0.0, "present", "ines calder", False),
              (10.0, "left", "ines calder", False), (20.0, "joined", "ines calder", False))
    assert away_windows(rows) == []


def test_another_external_still_in_the_call_means_no_mute():
    rows = tl((0.0, "present", "hana morita", True), (0.0, "present", "omar fell", True),
              (19.0, "left", "hana morita", True), (25.0, "joined", "hana morita", True))
    assert away_windows(rows) == []


def test_a_different_guest_arriving_is_not_the_same_guest_coming_back():
    rows = tl((0.0, "present", "hana morita", True), (19.0, "left", "hana morita", True),
              (25.0, "joined", "omar fell", True))
    assert away_windows(rows) == []


def test_plan_mutes_the_window_with_pads_and_keeps_findings_and_cut():
    rep = sample_report()
    conf = [f for f in rep["findings"] if f["confirmed"]]
    before = M.plan(conf, 45.0, 57.25, 1280, 720)
    mp = M.plan(conf, 45.0, 57.25, 1280, 720, away=away_windows(MTGC))
    assert mp.away == [(19.75, 25.75)] and (19.75, 25.75) in mp.mute
    assert mp.cut_at == before.cut_at and mp.blur == before.blur
    assert [m for m in mp.mute if m != (19.75, 25.75)] == before.mute
    assert "mute 19.8–25.8s (talk while the guest was away)" in mp.actions


def test_review_holds_and_does_not_add_a_finding():
    det = Detection(findings=[], participants=[
        {"t": 0.0, "event": "present", "name": "Hana Morita", "org": "Northgate Labs"},
        {"t": 0.0, "event": "present", "name": "Ines Calder", "org": "Tidewell"},
        {"t": 19.0, "event": "left", "name": "Hana Morita", "org": "Northgate Labs"},
        {"t": 25.0, "event": "joined", "name": "Hana Morita", "org": "Northgate Labs"}])
    rep = S.review(det, 57.25, (1280, 720))
    assert rep["findings"] == [] and rep["mask"]["away"] == [(19.75, 25.75)] and rep["mask"]["cut_at"] is None
    assert rep["verdict"] == "hold" and rep["exit"]["reason"] == "an external participant is still present at the end"


def test_mask_and_check_keeps_the_away_mute_and_its_recheck_unchanged(tmp_path, monkeypatch):
    rep = sample_report()
    rep["exit"]["timeline"] = MTGC
    runs, planned = [], []
    real_plan = M.plan

    def fake_run(cmd, **kw):
        runs.append(cmd)
        Path(cmd[-1]).write_bytes(b"0")

    def spy_plan(*a, **kw):
        planned.append(kw.get("away"))
        return real_plan(*a, **kw)

    monkeypatch.setattr(S.media, "run", fake_run)
    monkeypatch.setattr(S.M, "plan", spy_plan)
    monkeypatch.setattr(S, "relisten", lambda e, wav, spans, work: [{"span": list(s), "said": "", "values": [], "usd": 0}
                                                                     for s in spans])
    monkeypatch.setattr(S, "relook", lambda e, clean, ts, out, heavy: [{"t": t, "readable": [], "usd": 0} for t in ts])
    S.mask_and_check(object(), tmp_path / "mtgC.mp4", rep, tmp_path, heavy=False, work=tmp_path)
    assert planned == [[(19.0, 25.0, "hana morita")]] and rep["mask"]["away"] == [(19.75, 25.75)]
    assert "between(t,19.75,25.75)" in " ".join(runs[0]) and rep["mask_check"]["clean_of_secrets"] is True
    assert len(rep["mask_check"]["log"][0]["heard"]) == 1          # re-listen: the spoken finding only, as before


def test_page_and_note_show_the_away_mute_as_its_own_moment():
    rep = sample_report()
    n_findings = len(rep["findings"])
    rep["mask"]["away"] = [(19.75, 25.75)]
    ms = PG.moments(rep)
    assert [m["kind"] for m in ms] == ["away", "card_on_screen", "password_on_screen", "spoken_password", "after_guest"]
    page = PG.render(rep, mode="static")
    assert "Held — 5 moments" in page and "Talk while the guest was away" in page and "00:20–00:26" in page
    assert "- Muted 00:20–00:26: talk while the guest was away." in PG.recipient_report(rep)
    assert len(rep["findings"]) == n_findings
    assert "Held — 4 moments" in PG.render(sample_report(), mode="static")     # without the window: as before


def demo_with_away():
    rep = json.loads(DEMO.read_text())
    rep["mask"]["away"] = M.plan([], rep["exit"]["t"], rep["duration"], *rep["frame"],
                                 away=away_windows(rep["exit"]["timeline"])).away
    return rep


@pytest.mark.parametrize("line", ["The portal delay will be explained next week.",          # first live recap, Normal
                                  "Ines said they will explain the delay on the portal next week.",   # ... Stress
                                  "The team plans to price the next phase higher."])         # the cut tail
def test_recap_repeating_muted_talk_is_withheld(line):
    rep = demo_with_away()
    assert "mentions muted talk" in RC.screen(line, rep)


@pytest.mark.parametrize("line", ["The Q1 roadmap includes Supplier portal v2.", "Hana said the roadmap looks reasonable.",
                                  "The mail settings were also discussed.",
                                  "Next step: Northgate sends feedback next week."])
def test_recap_with_ordinary_words_passes(line):
    assert RC.screen(line, demo_with_away()) == []


def test_muted_words_are_only_words_heard_inside_muted_talk():
    mw = RC.muted_words(demo_with_away())
    assert {"delay", "portal", "mention", "explain", "understaff", "price"} <= mw
    assert not mw & {"reasonable", "roadmap", "wallet", "mail", "setting", "back", "dropp", "need"}
    assert RC.muted_words(sample_report() | {"transcript": []}) == set()
