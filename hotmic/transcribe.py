"""The meeting transcript that goes out with the clean copy: written by Muse Ember from the CLEAN copy only,
then every line is checked by code before it is kept.

    python -m hotmic transcribe <clean.mp4> --report <report.json> [--out transcript.json] [--approach chunks|whole]

Gate: recap.ready(report) is None (a clean copy exists and its re-check is clean); otherwise the command refuses
with the reason and writes nothing.

Ember watches and listens to the clip (picture and sound in one input) and returns lines with a speaker and a
time. Speakers are named from the video tiles / captions; the participant names of the report's exit timeline
are given as a hint. A speaker whose name is not visible is "Speaker 1", "Speaker 2", ...

Two ways to call Ember (chosen by measurement, see transcript_eval.py):
- "whole": the whole clip in one call;
- "chunks": 60 s pieces with 6 s overlap (as hotmic/chunker.py), cut by ffmpeg with re-encoding at exact offsets, stitched by time.

Every line is screened with the rules of the recap (recap.screen: finding values, Luhn, password with a value,
key formats, words heard only in muted talk), and a line that overlaps a muted span of the clean copy is
dropped as well. A dropped line is kept only as {start, end, reason} — its text is not stored.

report["transcript"] is the rough text of the ORIGINAL (heard while looking for secrets). It is never an input
of this module and never copied into transcript.json; recap.muted_words reads it only to know which words were
heard in muted talk, and only the screening verdict leaves.
"""
from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ember_core import EmberClient, text, video

from . import recap as RC
from .verify import away_windows

CHUNK_S = 60.0
OVERLAP_S = 6.0        # the same pieces as hotmic/chunker.py (CHUNK_S 60, OVERLAP_S 6): its cut files are reused
APPROACHES = ("whole", "chunks")
DEFAULT_APPROACH = "whole"        # measured 02.12 on mtgA+mtgB: see hotmic/results/transcript-eval.md
MAX_PARALLEL = 3
AWAY_PAD = 0.75

SCHEMA = {
    "type": "object",
    "properties": {"segments": {"type": "array", "items": {"type": "object", "properties": {
        "start": {"type": "number", "description": "seconds from the start of THIS clip when the line starts"},
        "end": {"type": "number", "description": "seconds from the start of THIS clip when the line ends"},
        "speaker": {"type": "string"},
        "text": {"type": "string", "description": "the words exactly as spoken"}},
        "required": ["start", "end", "speaker", "text"]}}},
    "required": ["segments"],
}

PROMPT = """Transcribe this meeting recording. Watch the video and listen to the sound.

Return every spoken line in order, one turn of one speaker per item:
- keep each item short: about 8 seconds at most. When a speaker talks longer, split the turn at sentence ends
  into several items of the same speaker, each with its own start and end;
- start, end: seconds from the start of THIS clip;
- speaker: the name shown on the video tile of the person who is talking (the active speaker is highlighted)
  or in a caption. Use only a name you can see. If you cannot see who is talking, use "Speaker 1",
  "Speaker 2", ... consistently. Never invent a name;
- text: the words exactly as spoken. Do not summarise, do not correct, do not add words.
Some audio may be silent (muted): write nothing for silence, do not guess what was said there.
If a line is cut off at the start or end of the clip, write only the words you hear."""


def _title(name: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in (name or "").split())


def names_hint(rep: dict | None) -> list[str]:
    """Participant names from the report's exit timeline (read from the tiles by the check), in order seen."""
    out = []
    for e in ((rep or {}).get("exit") or {}).get("timeline") or []:
        n = _title(str(e.get("name") or "").strip())
        if n and n not in out:
            out.append(n)
    return out


def prompt(names: list[str]) -> str:
    if not names:
        return PROMPT
    return PROMPT + ("\n\nParticipants whose names appear on the tiles in this call (spell them like this): "
                     + ", ".join(names) + ".")


# ---- calling Ember ------------------------------------------------------------------------------------
def _parse(data, offset: float, clip_dur: float | None) -> list[dict]:
    segs = []
    for s in ((data or {}).get("segments") or []) if isinstance(data, dict) else []:
        try:
            a, b = float(s.get("start", 0)), float(s.get("end", 0))
        except (TypeError, ValueError):
            continue
        t = str(s.get("text") or "").strip()
        if not t:
            continue
        if clip_dur is not None:
            a, b = min(max(a, 0.0), clip_dur), min(max(b, 0.0), clip_dur)
        b = max(a, b)
        segs.append({"start": round(offset + a, 2), "end": round(offset + b, 2),
                     "speaker": str(s.get("speaker") or "Speaker 1").strip() or "Speaker 1", "text": t})
    return segs


def call_clip(ember, clip: Path, names: list[str], *, offset: float = 0.0, duration: float | None = None,
              tag: str = "hotmic-transcribe", max_tokens: int = 3000) -> dict:
    parts = [text(prompt(names)), video(clip, duration_s=duration) if duration else video(clip)]
    r = ember.chat(parts, schema=SCHEMA, schema_name="hot_mic_transcript", max_tokens=max_tokens, temperature=0,
                   tag=f"{tag} {Path(clip).name}@{offset:g}", prompt_cache_key="hotmic-transcribe-v2")
    return {"segments": _parse(r.data, offset, duration), "usd": float(r.usd or 0.0), "call_id": r.call_id,
            "offset": offset, "duration": duration}


def spans(duration: float, chunk_s: float = CHUNK_S, overlap_s: float = OVERLAP_S) -> list[tuple[float, float]]:
    """[(start, end)] covering [0, duration], consecutive pieces overlap by overlap_s; one piece when short."""
    if duration <= chunk_s:
        return [(0.0, round(duration, 3))]
    out, s = [], 0.0
    while True:
        e = min(s + chunk_s, duration)
        out.append((round(s, 3), round(e, 3)))
        if e >= duration:
            return out
        s = e - overlap_s


def stitch(pieces: list[dict], overlap_s: float = OVERLAP_S) -> list[dict]:
    """Join the lines of overlapping pieces by time. Each boundary sits 1 s after the next piece starts:
    a line that starts before it belongs to the earlier piece (which heard it from its first word), a line
    that starts after it to the later piece. pieces: [{offset, duration, segments(absolute times)}]."""
    pieces = sorted(pieces, key=lambda p: p["offset"])
    out = []
    for k, p in enumerate(pieces):
        lo = pieces[k]["offset"] + 1.0 if k > 0 else float("-inf")
        hi = pieces[k + 1]["offset"] + 1.0 if k + 1 < len(pieces) else float("inf")
        out += [s for s in p["segments"] if lo <= s["start"] < hi]
    return sorted(out, key=lambda s: (s["start"], s["end"]))


def cut(src: Path, pieces: list[tuple[float, float]], work: Path, runner=subprocess.run) -> list[Path]:
    """One local ffmpeg job, one input, one re-encoded output per piece (exact offsets)."""
    work.mkdir(parents=True, exist_ok=True)
    outs = [work / f"{src.stem}_t{k:02d}.mp4" for k in range(len(pieces))]
    if all(p.exists() and p.stat().st_size > 0 for p in outs):
        return outs
    argv = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src)]
    for (a, b), o in zip(pieces, outs):
        argv += ["-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(o)]
    r = runner(argv, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"cutting failed: {(r.stderr or '')[-300:]}")
    return outs


def run(ember, clip: Path, names: list[str], *, approach: str = DEFAULT_APPROACH, duration: float | None = None,
        work: Path | None = None, cutter=cut, tag: str = "hotmic-transcribe") -> dict:
    """Ember on one clip → {segments, usd, calls}. No screening here (see transcribe())."""
    if approach not in APPROACHES:
        raise ValueError(f"approach must be one of {APPROACHES}")
    clip = Path(clip)
    if duration is None:
        from ember_core.client import ffprobe_duration
        duration = ffprobe_duration(str(clip))
    if approach == "whole":
        r = call_clip(ember, clip, names, duration=duration, tag=tag)
        return {"segments": r["segments"], "usd": r["usd"], "calls": [r["call_id"]]}
    pcs = spans(duration)
    if len(pcs) == 1:
        r = call_clip(ember, clip, names, duration=duration, tag=tag)
        return {"segments": r["segments"], "usd": r["usd"], "calls": [r["call_id"]]}
    files = cutter(clip, pcs, Path(work or clip.parent / f"{clip.stem}-pieces"))
    with ThreadPoolExecutor(MAX_PARALLEL) as ex:
        res = list(ex.map(lambda x: call_clip(ember, x[0], names, offset=x[1][0], duration=x[1][1] - x[1][0],
                                              tag=tag), zip(files, pcs)))
    return {"segments": stitch(res), "usd": sum(r["usd"] for r in res), "calls": [r["call_id"] for r in res]}


# ---- the code check -----------------------------------------------------------------------------------
def silent_spans(rep: dict) -> list[tuple[float, float]]:
    """Every span of the clean copy that is silent or cut by design: the mutes of the mask (spoken secrets,
    a guest away), the cut tail (recap.muted_spans) and — for a report made before the mask wrote "away" — the
    guest-away windows of the exit timeline."""
    m = rep.get("mask") or {}
    out = [(float(a), float(b)) for a, b in m.get("mute") or []] + RC.muted_spans(rep)
    if "away" not in m:
        tl = (rep.get("exit") or {}).get("timeline") or []
        out += [(float(a) + AWAY_PAD, float(b) + AWAY_PAD) for a, b, _ in away_windows(tl)]
    return sorted(out)


def _flat(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in x.values() for s in _flat(v)]
    if isinstance(x, (list, tuple)):
        return [s for v in x for s in _flat(v)]
    return []


def _alnum(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def _wordlist(s: str) -> list[str]:
    return [w for w in (_alnum(x) for x in (s or "").split()) if w]


ROW_WIN_S = 10.0      # a listening row of report["transcript"] covers ~10 s from its t (hotmic/listen.py WIN_S)
ROW_PAD_S = 1.0       # a word's time inside a row is an estimate: widen the muted spans by this much
MIN_RUN = 3           # a run of muted words shorter than this is not matched on its own


def muted_runs(rep: dict, muted: list[tuple[float, float]]) -> list[str]:
    """The words of the original's rough listening rows that fall in a muted or cut span, as runs of consecutive
    words. A word's time is estimated by its position in its row, spread over the row's window (as
    recap.muted_words does); the audible words of the same row are not included."""
    dur = float(rep.get("duration") or 0)
    out = []
    for r in rep.get("transcript") or []:
        for said in _flat(r.get("said")):
            a = float(r.get("t", 0))
            b = min(a + ROW_WIN_S, dur) if dur else a + ROW_WIN_S
            words = said.split()
            n = max(len(words), 1)
            run = []
            for i, w in enumerate(words):
                t = a + (b - a) * (i + 0.5) / n
                if any(x - ROW_PAD_S <= t <= y + ROW_PAD_S for x, y in muted):
                    run.append(w)
                    continue
                if len(run) >= MIN_RUN:
                    out.append(" ".join(run))
                run = []
            if len(run) >= MIN_RUN:
                out.append(" ".join(run))
    return out


def original_texts(rep: dict, muted: list[tuple[float, float]] | None = None) -> list[str]:
    """Text of the ORIGINAL that must never reach the transcript: the words of the rough listening rows that fall
    in a muted or cut span (muted_runs), what the re-check heard (mask_check.log[].heard), and the evidence of
    every finding. A finding's context is the join of the listening rows around it (hotmic/scan.py), so its muted
    part is already covered by muted_runs and its audible part may be transcribed; a report without listening
    rows keeps the whole context forbidden."""
    muted = silent_spans(rep) if muted is None else muted
    rows = rep.get("transcript") or []
    out = muted_runs(rep, muted)
    for lg in (rep.get("mask_check") or {}).get("log") or []:
        out += _flat(lg.get("heard"))
    for f in rep.get("findings") or []:
        out += _flat(f.get("evidence")) + ([] if rows else _flat(f.get("context")))
    return [x for x in out if x and x.strip()]


SHINGLE = 5


def leak_hits(txt: str, rep: dict, muted: list[tuple[float, float]] | None = None) -> list[str]:
    """Pieces of what must not leave: any 4+ character piece of a finding value (spaces and punctuation ignored),
    and any run of 5 words (or the whole string, when shorter) of the original text of muted talk
    (original_texts)."""
    reasons = []
    flat = _alnum(txt)
    for f in rep.get("findings") or []:
        v = _alnum(f.get("value") or "")
        if len(v) >= 4 and any(v[i:i + 4] in flat for i in range(len(v) - 3)):
            reasons.append(f"contains part of a finding value ({f.get('kind') or 'finding'})")
            break
    words = _wordlist(txt)
    joined = " " + " ".join(words) + " "
    for o in original_texts(rep, muted):
        ow = _wordlist(o)
        if len(ow) < 2:
            continue
        grams = [ow] if len(ow) <= SHINGLE else [ow[i:i + SHINGLE] for i in range(len(ow) - SHINGLE + 1)]
        if any(" " + " ".join(g) + " " in joined for g in grams):
            reasons.append("repeats text of the original muted talk")
            break
    return reasons


def screen_segment(seg: dict, rep: dict, muted: list[tuple[float, float]] | None = None) -> list[str]:
    """Reasons to withhold one line (empty = keep). No reason quotes the line or a value."""
    reasons = list(RC.screen(seg["text"], rep)) + leak_hits(seg["text"], rep, muted)
    for a, b in (silent_spans(rep) if muted is None else muted):
        if seg["start"] < b and seg["end"] > a:
            reasons.append(f"falls in a muted or cut span ({a:.1f}–{b:.1f}s)")
            break
    return reasons


def check_segments(segments: list[dict], rep: dict) -> tuple[list[dict], list[dict]]:
    muted = silent_spans(rep)
    keep, held = [], []
    for s in segments:
        why = screen_segment(s, rep, muted)
        if why:
            held.append({"start": s["start"], "end": s["end"], "reason": "; ".join(why)})
        else:
            keep.append({k: s[k] for k in ("start", "end", "speaker", "text")})
    return keep, held


def gate(clean: Path, rep: dict) -> str | None:
    """Why a transcript must not be written for this clip and report (None = it may)."""
    why = RC.ready(rep)
    if not why and rep.get("clean_copy") and Path(clean).name != rep["clean_copy"]:
        why = f"{Path(clean).name} is not the clean copy of this report"
    return why


def transcribe(ember, clean: Path, rep: dict, *, approach: str = DEFAULT_APPROACH, work: Path | None = None,
               duration: float | None = None, cutter=cut) -> dict:
    """The transcript.json document for a check folder (contract of PLAN-NOTETAKER.md)."""
    clean = Path(clean)
    model = getattr(ember, "model", "muse-ember")
    doc = {"source": "clean", "model": model, "approach": approach, "segments": [], "withheld": [],
           "check": {"passed": False, "reasons": []}}
    why = gate(clean, rep)
    if why:
        doc["check"]["reasons"] = [why]
        return doc
    res = run(ember, clean, names_hint(rep), approach=approach, work=work,
              duration=duration if duration is not None else rep.get("duration"), cutter=cutter)
    keep, held = check_segments(res["segments"], rep)
    raw_orig = {(r.get("said") or "").strip() for r in rep.get("transcript") or []} - {""}
    leaked = [s for s in keep if s["text"] in raw_orig or leak_hits(s["text"], rep)]
    recheck = [s for s in keep if screen_segment(s, rep)]
    reasons = []
    if held:
        reasons.append(f"{len(held)} line(s) withheld: " + "; ".join(sorted({h['reason'] for h in held})))
    if not res["segments"]:
        reasons.append("Ember returned no lines")
    if leaked or recheck:
        reasons.append("a kept line failed the re-check")
    doc.update({"segments": keep, "withheld": held, "usd": round(res["usd"], 6), "calls": res["calls"],
                "check": {"passed": bool(res["segments"]) and not leaked and not recheck, "reasons": reasons}})
    return doc


def transcribe_folder(clean: Path, report: Path, ember, *, out: Path | None = None, approach: str = DEFAULT_APPROACH,
                      work: Path | None = None, echo=print) -> tuple[int, dict]:
    report = Path(report).resolve()
    rep = json.loads(report.read_text())
    why = gate(Path(clean), rep)
    if why:
        echo(f"transcript refused: {why}")
        return 2, {}
    doc = transcribe(ember, Path(clean), rep, approach=approach, work=work)
    dest = Path(out) if out else report.parent / "transcript.json"
    dest.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    echo(f"{len(doc['segments'])} line(s) kept, {len(doc['withheld'])} withheld · check "
         f"{'passed' if doc['check']['passed'] else 'NOT passed'} · Ember ${doc.get('usd', 0):.5f} · {dest}")
    return (0 if doc["check"]["passed"] else 1), doc

