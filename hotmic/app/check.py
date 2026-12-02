"""`python -m hotmic check <file.mp4>`: the whole loop on one recording, with a readable terminal log.

Ember watches and listens (scan) → code checks every finding → ffmpeg makes the clean copy → Ember re-watches
and re-listens to the clean copy (the mask widens if anything is still there) → real frames for the screen →
report.json, report.html, recipient-report.txt in the output folder. Nothing is sent anywhere.
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import time
from pathlib import Path

from ember_core import EmberClient

from .. import mask as M
from .. import notes as NT
from .. import recap as RC
from .. import scan as S
from .. import scene as SC
from . import frames as FR
from . import page as PG

DEFAULT_LANE, DEFAULT_BUDGET = "hotmic-check", "1.00"
STRESS_NOTE = ("Stress test: the mute for spoken secrets is deliberately shifted by {s:g} s to mimic the timestamp drift "
               "I measured. The re-check has to catch it.")


def _day(path: Path) -> str:
    d = dt.date.fromtimestamp(path.stat().st_mtime)
    return f"{d:%a, %b} {d.day}"


def _say(echo, msg: str = "") -> None:
    echo(msg)


def check(path: Path, out: Path, *, title: str | None = None, date: str | None = None,
          to: str = "client@example.com", subject: str = "Recap and recording from today",
          internal_orgs=S.INTERNAL_ORGS, heavy: bool = False, lane: str = DEFAULT_LANE,
          budget: str = DEFAULT_BUDGET, ember: EmberClient | None = None, echo=print,
          tight_start: bool = False, stress_shift: float = 0.0, findings_from: Path | None = None,
          recap: bool = False, notes: bool = False) -> dict:
    path, out = Path(path).resolve(), Path(out).resolve()
    if not path.exists():
        raise SystemExit(f"not found: {path}")
    if path.suffix.lower() != ".mp4":
        raise SystemExit("Hot Mic checks .mp4 recordings (video with its sound track)")
    if not heavy:
        missing = [b for b in ("ffmpeg", "ffprobe") if not shutil.which(b)]
        if missing:
            raise SystemExit(f"{' and '.join(missing)} not found on PATH — install ffmpeg first")
    out.mkdir(parents=True, exist_ok=True)
    ember = ember or EmberClient(lane=lane, lane_budget_usd=budget)
    t0 = time.time()
    _say(echo, f"Hot Mic · {path.name}")
    earlier = None
    if findings_from:
        earlier = json.loads((Path(findings_from) / "report.json").read_text())
        if earlier.get("source") != path.name:
            raise SystemExit(f"{findings_from} is a check of {earlier.get('source')}, not of {path.name}")
        _say(echo, f"Findings from an earlier check of this recording ({Path(findings_from).name}): no new detection; "
                   "Ember is used only for the re-check of the new clean copy.")
    else:
        _say(echo, "Ember is watching and listening to the whole recording (video and sound in one input)…")
    pads = (M.SPOKEN_PAD_BEFORE, M.SPOKEN_PAD_AFTER)
    if tight_start:
        _say(echo, f"Option --tight-start: the first mute covers only the spoken span (no {pads[0]:g} s / {pads[1]:g} s "
                   "safety margin), so the re-check loop has something to catch.")
        M.SPOKEN_PAD_BEFORE = M.SPOKEN_PAD_AFTER = 0.0
    plan = M.plan
    if stress_shift:
        _say(echo, STRESS_NOTE.format(s=stress_shift))

        def shifted_plan(confirmed, *a, **kw):   # only the mute moves; the re-check still listens where the secret was
            moved = [{**f, "start": f["start"] + stress_shift, "end": f["end"] + stress_shift}
                     if f["kind"].startswith("spoken") else f for f in confirmed]
            return plan(moved, *a, **kw)
        M.plan = shifted_plan
    # the blur of an on-screen secret starts where its screen began (picture jump in its box), never after the model's time
    cut = SC.FfmpegSceneCut(out / "work", lane=S.MEDIA_LANE, heavy=heavy, lookahead=M.SCENE_AHEAD)
    try:
        if earlier is not None:
            drop = ("mask_check", "clean_copy", "app", "replayed", "recheck_usd", "total_usd", "checked_at",
                    "wall_s_total", "stress_shift_s", "tight_start")
            rep = {k: v for k, v in earlier.items() if k not in drop}
            rep["findings_from"] = Path(findings_from).name
            if rep["verdict"] == "hold":
                (out / "work").mkdir(parents=True, exist_ok=True)
                S.mask_and_check(ember, path, rep, out, heavy=heavy, work=out / "work", scene_cut=cut)
        else:
            rep = S.scan(path, out, internal_orgs=internal_orgs, do_mask=True, ember=ember, heavy=heavy,
                         work_dir=out / "work", scene_cut=cut)
    finally:
        M.SPOKEN_PAD_BEFORE, M.SPOKEN_PAD_AFTER = pads
        M.plan = plan
    if stress_shift:
        rep["stress_shift_s"] = stress_shift
    if tight_start:
        rep["tight_start"] = {"spoken_pad_s": [0.0, 0.0], "default_spoken_pad_s": list(pads)}
    _say(echo, f"  {rep['duration']:.0f} s · {len(rep['chunks'])} video chunk(s) · {rep['audio_windows']} audio windows "
               f"({rep['silent_windows']} silent, skipped) · {len(rep['calls'])} Ember calls · ${rep['cost_usd']:.4f}")
    _say(echo, "")
    _say(echo, "Findings, each checked by code:")
    if not rep["findings"]:
        _say(echo, "  none")
    for f in rep["findings"]:
        mark = "confirmed" if f["confirmed"] else "rejected "
        _say(echo, f"  {PG.mmss(f['start'])}–{PG.mmss(f['end'])}  {f['kind']:<19} {mark}  {f['reason']}")
    _say(echo, f"Participants: {rep['exit']['reason']}.")
    if rep["mask"]["actions"]:
        _say(echo, "")
        _say(echo, "Clean copy (ffmpeg):")
        for a in rep["mask"]["actions"]:
            _say(echo, f"  {a}")
    rc = PG.recheck(rep)
    if rc["ran"]:
        _say(echo, "")
        _say(echo, "Ember re-watched and re-listened to the clean copy:")
        for r in rc["rounds"]:
            _say(echo, f"  round {r['round']}")
            for x in r["lines"]:
                _say(echo, f"    {x['text']}")
            for x in r["leaks"]:
                _say(echo, f"    ! {x}")
        _say(echo, "  " + ("clean — nothing readable or audible" if rc["clean"] else
                          "NOT clean — held for a person"))
    clean = out / rep["clean_copy"] if rep.get("clean_copy") else None
    grab = FR.ffmpeg_grab(path, clean, out / "work", width=int(rep["frame"][0]), heavy=heavy, lane=S.MEDIA_LANE)
    frames = FR.build(rep, out, grab)
    rep["app"] = {"title": title or path.stem, "date": date or _day(path),
                  "to": to, "subject": subject, "original_name": path.name, "source_path": str(path),
                  "frames": frames}
    rep["replayed"] = False
    rep["recheck_usd"] = round(rc.get("usd", 0.0), 7) if rc["ran"] else 0.0
    rep["total_usd"] = round(rep["cost_usd"] + rep["recheck_usd"], 7)
    nts = None
    if notes:   # off by default; the notes carry the recap too (one call)
        _say(echo, "")
        _say(echo, "Ember writes the notes from the clean copy; code checks every field before it is attached…")
        nts = NT.write(ember, clean or out / "-", rep)
        rep["notes"], rep["recap"] = NT.as_json(nts), NT.as_recap(nts)
        rep["total_usd"] = round(rep["total_usd"] + nts["usd"], 7)
        _say(echo, f"  {len(nts['recap'])} recap line(s) · {len(nts['decisions'])} decision(s) · "
                   f"{len(nts['action_items'])} action item(s) · {len(nts['withheld'])} withheld")
        for w in nts["withheld"]:
            _say(echo, f"  withheld {w['field']}: {w['reason']}")
    elif recap:   # off by default: earlier runs and their reports stay as they were
        _say(echo, "")
        _say(echo, "Ember writes the recap from the clean copy; code checks it before it is attached…")
        rep["recap"] = RC.write(ember, clean or out / "-", rep)
        rep["total_usd"] = round(rep["total_usd"] + rep["recap"]["usd"], 7)
        for x in RC.attached(rep):
            _say(echo, f"  {x}")
        if RC.withheld_line(rep):
            _say(echo, "  " + RC.withheld_line(rep))
    rep["checked_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rep["wall_s_total"] = round(time.time() - t0, 1)
    (out / "report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    (out / "report.html").write_text(PG.render(rep, mode="report"))
    if nts is not None:
        NT.save(nts, rep, out)                      # notes.json + recipient-report.txt with Decisions / Action items
    else:
        (out / "recipient-report.txt").write_text(PG.recipient_report(rep))
    _say(echo, "")
    verdict = {"hold": "HELD — not sent", "clear": "CLEAR to send"}[rep["verdict"]]
    _say(echo, f"{verdict} · {len(PG.moments(rep))} moment(s) · Ember total ${rep['total_usd']:.4f} "
               f"(${rep['total_usd'] / max(rep['duration'] / 60, 1e-9):.4f}/min) · {rep['wall_s_total']:.0f} s")
    _say(echo, f"Report:      {out / 'report.json'}")
    _say(echo, f"Page:        {out / 'report.html'}   (live: python -m hotmic serve {out})")
    if clean and clean.exists():
        _say(echo, f"Clean copy:  {clean}")
    return rep
