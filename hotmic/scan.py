"""Hot Mic end to end: detect (Ember) → verify (code) → participant rule → mask plan → clean copy + report.

    python -m hotmic.scan <recording.mp4> [--internal-org Tidewell] [--mask] [--out DIR] [--local]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from ember_core import EmberClient, media

from . import detect as D
from . import mask as M
from .verify import away_windows, last_external_exit, verify_finding

LANE = "hotmic"
LANE_BUDGET = "0.80"


def default_client() -> EmberClient:
    """Spend lane and its budget: env HOTMIC_LANE / HOTMIC_LANE_BUDGET (each run gets its own lane)."""
    return EmberClient(lane=os.environ.get("HOTMIC_LANE", LANE),
                       lane_budget_usd=os.environ.get("HOTMIC_LANE_BUDGET", LANE_BUDGET))
MEDIA_LANE = "CT2911-EMBER-HOTMIC"
CHUNK_DIR = Path(__file__).resolve().parents[2] / "media" / "hotmic" / "work" / "chunks"
# Internal organisations: people of these orgs never count as guests. Tidewell hosts the staged demo meetings.
INTERNAL_ORGS = ("Tidewell", "RetailBox")


def frame_size(path: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True).stdout
    w, h = out.strip().split(",")[:2]
    return int(w), int(h)


def review(det: D.Detection, duration: float, frame: tuple[int, int], internal_orgs=INTERNAL_ORGS) -> dict:
    rows = []
    for f in det.findings:
        f = {k: v for k, v in f.items() if k not in ("confirmed", "check", "reason")}
        if f.get("kind", "").startswith("spoken") and det.transcript:
            # a sentence can be split across windows: "...the password is" | "Blue Harbor seventy seven"
            ctx = " ".join(r["said"] for r in det.transcript if f["start"] - 12 <= r["t"] <= f["end"])
            f["context"] = ctx[-600:]
        v = verify_finding(f)
        rows.append({**f, "confirmed": v.confirmed, "check": v.check, "reason": v.reason})
    ex = last_external_exit(det.participants, internal_orgs=internal_orgs)
    confirmed = [r for r in rows if r["confirmed"]]
    mp = M.plan(confirmed, ex.t, duration, *frame, away=away_windows(ex.timeline))
    return {"duration": duration, "frame": list(frame), "findings": rows,
            "exit": {"t": ex.t, "externals": ex.externals, "reason": ex.reason, "timeline": ex.timeline},
            "mask": {"mute": mp.mute, "blur": mp.blur, "cut_at": mp.cut_at, "actions": mp.actions, "away": mp.away},
            "verdict": "hold" if (confirmed or mp.cut_at is not None or mp.away) else "clear",
            "transcript": det.transcript,
            "cost_usd": det.usd, "calls": det.calls}


def report_md(name: str, rep: dict) -> str:
    lines = [f"# Hot Mic report — {name}", "",
             f"Verdict: **{'HOLD — clean copy made' if rep['verdict'] == 'hold' else 'CLEAR to send'}** · "
             f"{rep['duration']:.0f} s reviewed · Ember cost ${rep['cost_usd']:.5f}", ""]
    if rep["mask"]["actions"]:
        lines += ["## What was removed", ""] + [f"- {a}" for a in rep["mask"]["actions"]] + [""]
    lines += ["## Findings", "", "| time | kind | value (masked) | checked by code | |", "|---|---|---|---|---|"]
    for f in rep["findings"]:
        val = f.get("value") or ""
        shown = val[:4] + "…" + val[-2:] if len(val) > 8 else "…"
        lines.append(f"| {f['start']:.1f}–{f['end']:.1f}s | {f['kind']} | `{shown}` | {f['reason']} | "
                     f"{'✅ confirmed' if f['confirmed'] else '— rejected'} |")
    lines += ["", f"Participants: {rep['exit']['reason']}."]
    return "\n".join(lines) + "\n"


def scan(path: Path, out_dir: Path, *, internal_orgs=INTERNAL_ORGS, do_mask: bool = False,
         ember: EmberClient | None = None, fps: float | None = None, chunk_s: float | None = 60.0,
         heavy: bool = True, work_dir: Path | None = None, scene_cut=None) -> dict:
    """heavy=True: ffmpeg jobs go to the remote job queue; heavy=False: local ffmpeg.
    work_dir: where chunks and audio windows go (default: the campaign media folder)."""
    path, out_dir = Path(path).resolve(), Path(out_dir).resolve()
    work = Path(work_dir).resolve() if work_dir else CHUNK_DIR / path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    ember = ember or default_client()
    duration = D.probe_duration(path)
    t0 = time.time()
    from . import chunker
    from .listen import listen
    chunks, wav = chunker.cut(path, duration, work, chunk_s=chunk_s or duration + 1, heavy=heavy)
    det = D.detect(ember, path, chunks=chunks, fps=fps)
    # speech: the model's timestamps drift, so spoken findings come from short audio windows (hotmic.listen)
    heard = listen(ember, wav, work / "windows")
    hints = [f for f in det.findings if f["kind"].startswith("spoken")]
    det.findings = sorted([f for f in det.findings if not f["kind"].startswith("spoken")] + heard["findings"],
                          key=lambda f: f["start"])
    det.calls += heard["calls"]
    det.transcript = [{"t": w["a"], "said": w.get("said", "")} for w in heard["windows"] if w.get("said")]
    rep = review(det, duration, frame_size(path), internal_orgs)
    rep["wall_s"] = round(time.time() - t0, 1)
    rep["source"] = path.name
    rep["chunks"] = [[c.offset, round(c.offset + c.duration, 3)] for c in chunks]
    rep["video_spoken_hints"] = hints
    rep["audio_windows"] = len(heard["windows"])
    rep["silent_windows"] = sum(1 for w in heard["windows"] if w.get("skipped"))
    rep["listen_complete"] = heard["complete"]      # False = a window was refused by the budget or failed
    rep["listen_failed"] = heard["failed"]
    if not heard["complete"]:
        rep["verdict"] = "hold"                      # never clear a recording that was not fully heard
    if do_mask and rep["verdict"] == "hold":
        mask_and_check(ember, path, rep, out_dir, heavy=heavy, work=work, scene_cut=scene_cut)
    (out_dir / f"{path.stem}.report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    (out_dir / f"{path.stem}.report.md").write_text(report_md(path.name, rep))
    return rep


# ---- mask, then make Ember listen to the clean copy again -------------------------------------------------
def _alnum(s: str) -> str:
    """Numbers (digits or number words: cards, PINs) compare as digits; anything else as lower-case alnum."""
    import re
    from .verify import NUMBER_WORDS, words_to_digits
    s = s or ""
    words = re.findall(r"[A-Za-z]+", s)
    if all(w.lower() in NUMBER_WORDS or w.lower() in ("double", "triple") for w in words) and \
            len(words_to_digits(s)) >= 3:
        return words_to_digits(s)
    return "".join(ch for ch in s.lower() if ch.isalnum())


def leaked(original: str, heard: str, min_run: int = 3) -> bool:
    """True if `heard` still contains a run of >= min_run characters of the secret (digits or letters)."""
    from .verify import words_to_digits
    a = _alnum(original)
    b = words_to_digits(heard) if a.isdigit() else _alnum(heard)
    if len(a) < min_run or len(b) < min_run:
        return False
    return any(a[i:i + min_run] in b for i in range(len(a) - min_run + 1))


def audio_cmd(src: str, dst: str) -> list[str]:
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000",
            "-c:a", "pcm_s16le", dst]


def relisten(ember: EmberClient, wav: Path, spans: list[tuple[float, float]], work: Path) -> list[dict]:
    """One short call per muted span (±2 s): what can still be heard there?"""
    from ember_core import audio, text
    from ember_core.listen import read_pcm, write_window
    from .listen import INSTRUCTIONS, SCHEMA
    pcm, sr = read_pcm(wav)
    dur = len(pcm) / sr
    out = []
    for a, b in spans:
        a2, b2 = max(0.0, a - 2.0), min(dur, b + 2.0)
        p = work / f"{wav.stem}_relisten_{a2:.1f}-{b2:.1f}.wav"
        write_window(pcm, sr, a2, b2, p)
        r = ember.chat([text(INSTRUCTIONS), audio(p, duration_s=b2 - a2)], schema=SCHEMA, max_tokens=900,
                       temperature=0, tag=f"hotmic-relisten {wav.stem}@{a2:.0f}")
        d = r.data or {}
        out.append({"span": [a2, b2], "said": d.get("said", ""), "values": [f.get("value", "") for f in
                                                                          d.get("findings") or []], "usd": r.usd})
    return out


LOOK_SCHEMA = {"type": "object", "properties": {"readable": {"type": "array", "items": {"type": "string"},
               "description": "every card number, key, token or password that can still be read, exactly as shown"}},
               "required": ["readable"]}
LOOK_PROMPT = ("This is a frame from a recording that was redacted before sending. List every payment card number, "
               "API key, access key, token, private key or password that is still readable on it, even partly, "
               "exactly as shown. Blurred areas are not readable. Return an empty list if nothing is readable.")


def relook(ember: EmberClient, clean: Path, times: list[float], work: Path, heavy: bool = True) -> list[dict]:
    """Frames of the clean copy at the blurred moments (one ffmpeg job), each read by Ember at full size."""
    from PIL import Image
    from ember_core import image, text
    from .tools.frames import grid_cmd
    w, h = frame_size(clean)
    ts = times if len(times) > 1 else times * 2
    grid = work / f"{clean.stem}.relook.jpg"
    media.run(grid_cmd(str(clean), str(grid), ts, cols=1, width=w), lane=MEDIA_LANE, timeout="10m", heavy=heavy)
    big = Image.open(grid)
    th = big.height // len(ts)
    out = []
    for k, t in enumerate(times):
        fp = work / f"{clean.stem}.relook_{t:.1f}.jpg"
        big.crop((0, k * th, big.width, (k + 1) * th)).save(fp, quality=92)
        r = ember.chat([text(LOOK_PROMPT), image(fp)], schema=LOOK_SCHEMA, max_tokens=600, temperature=0,
                       tag=f"hotmic-relook {clean.stem}@{t:.0f}")
        out.append({"t": t, "readable": (r.data or {}).get("readable", []), "usd": r.usd, "frame": fp.name})
    return out


def mask_and_check(ember: EmberClient, path: Path, rep: dict, out_dir: Path, rounds: int = 3,
                   heavy: bool = True, work: Path | None = None, scene_cut=None) -> None:
    """Mask → re-listen every muted span of the clean copy → widen and redo while any part of a secret is heard.
    scene_cut (hotmic.scene.FfmpegSceneCut or any scene_cut(src, t0, t1, box)): the blur of an on-screen secret does not
    start before the last picture jump in its box inside the margin."""
    confirmed = [f for f in rep["findings"] if f["confirmed"]]
    spoken = [i for i, f in enumerate(confirmed) if f["kind"].startswith("spoken")]
    clean = out_dir / f"{path.stem}.clean.mp4"
    widen: dict[int, float] = {}
    grow: dict[int, float] = {}
    log = []
    for rnd in range(rounds):
        mp = M.plan(confirmed, rep["exit"]["t"], rep["duration"], *rep["frame"], widen=widen, grow_box=grow,
                    away=away_windows(rep["exit"].get("timeline") or []),
                    scene_cut=scene_cut, src=str(path))
        media.run(M.ffmpeg_cmd(str(path), str(clean), mp), lane=MEDIA_LANE, timeout="30m", heavy=heavy)
        cut = mp.cut_at if mp.cut_at is not None else rep["duration"] + 1
        entry = {"round": rnd, "mute": mp.mute, "blur": [{k: b[k] for k in ("x", "y", "w", "h", "finding")}
                                                          for b in mp.blur], "leaks": []}
        # by ear: what can still be heard where the mute is?
        live = [i for i in spoken if confirmed[i]["start"] < cut]
        if live:
            wav = out_dir / f"{path.stem}.clean.wav"
            media.run(audio_cmd(str(clean), str(wav)), lane=MEDIA_LANE, timeout="10m", heavy=heavy)
            spans = [(max(0.0, confirmed[i]["start"] - M.SPOKEN_PAD_BEFORE - widen.get(i, 0.0)),
                      confirmed[i]["end"] + M.SPOKEN_PAD_AFTER + widen.get(i, 0.0)) for i in live]
            heard = relisten(ember, wav, spans, work or out_dir)
            entry["heard"] = heard
            for i, h in zip(live, heard):
                if any(leaked(confirmed[i].get("value", ""), v) for v in h["values"]) or \
                        leaked(confirmed[i].get("value", ""), h["said"]):
                    entry["leaks"].append({"finding": i, "how": "heard"})
                    widen[i] = widen.get(i, 0.0) + 2.5
            wav.unlink()                   # this run's own temporary file, removed by explicit path
        # by eye: can a blurred secret still be read?
        blurs = [b for b in mp.blur if (b["start"] + b["end"]) / 2 < cut]
        if blurs:
            seen = relook(ember, clean, [round((b["start"] + b["end"]) / 2, 2) for b in blurs], out_dir, heavy=heavy)
            entry["seen"] = seen
            for b, sv in zip(blurs, seen):
                i = b["finding"]
                if any(leaked(confirmed[i].get("value", ""), v, min_run=6) for v in sv["readable"]):
                    entry["leaks"].append({"finding": i, "how": "seen"})
                    grow[i] = grow.get(i, 0.0) + 0.5
        entry["widen_s"] = {str(i): w for i, w in widen.items()}      # extra seconds of mute per finding, next round
        entry["grow_box"] = {str(i): g for i, g in grow.items()}     # extra blur-box growth per finding, next round
        log.append(entry)
        if not entry["leaks"]:
            break
    rep["mask"]["actions"] = mp.actions
    rep["mask"]["mute"], rep["mask"]["blur"], rep["mask"]["cut_at"] = mp.mute, mp.blur, mp.cut_at
    rep["mask"]["away"] = mp.away
    rep["mask_check"] = {"rounds": len(log), "clean_of_secrets": not (log and log[-1].get("leaks")), "log": log}
    if log and log[-1].get("leaks"):
        rep["verdict"] = "hold"
        rep["mask"]["actions"].append("⚠️ a secret is still audible after masking — not sent, needs a human")
    rep["clean_copy"] = clean.name


def main():
    ap = argparse.ArgumentParser(description="Hot Mic: review a recording before it leaves the team.")
    ap.add_argument("recording", type=Path)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--internal-org", action="append", default=None)
    ap.add_argument("--mask", action="store_true", help="make the clean copy (ffmpeg)")
    ap.add_argument("--fps", type=float, default=None)
    ap.add_argument("--local", action="store_true", help="run ffmpeg on this machine instead of the job queue")
    a = ap.parse_args()
    rep = scan(a.recording, a.out or a.recording.parent / "hotmic-out", internal_orgs=a.internal_org or INTERNAL_ORGS,
               do_mask=a.mask, fps=a.fps, heavy=not a.local)
    print(json.dumps({"verdict": rep["verdict"], "confirmed": sum(f["confirmed"] for f in rep["findings"]),
                      "candidates": len(rep["findings"]), "cut_at": rep["mask"]["cut_at"],
                      "usd": rep["cost_usd"]}, indent=1))


if __name__ == "__main__":
    main()
