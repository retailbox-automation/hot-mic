"""How well Hot Mic's transcript matches what was actually said: a reproducible measurement on the staged
meetings of the corpus (TTS voices, a script known line by line).

    python -m hotmic transcript-eval --approach whole chunks --meetings mtgA mtgB --work <dir> [--out <md>]

Reference: the lines (speaker, text) of hotmic/corpus/spec*.py MEETINGS. The start of each line is laid out
exactly as hotmic/corpus/build.py did it (1.0 s lead, then each TTS clip + 0.55 s gap), from the lengths of the
cached TTS clips; a clip whose sidecar text differs from the script leaves the meeting without start times.

Measured on the ORIGINAL recordings (nothing is masked there, so every line counts), per meeting and in total:
- WER raw: whitespace tokens as written (case and punctuation count);
- WER normalised: lower case, no punctuation, numbers in words and in digits brought to one form
  ("forty two" = "42", "four seven one six" = "4716"), consecutive numbers joined;
- speaker accuracy: share of reference words (normalised) whose aligned word carries the right speaker
  (a deleted word counts as wrong);
- start error: median |start of the transcript line that holds the first word of a reference line − reference start|;
- 95 % bootstrap interval over reference lines (2 000 resamples, seed 7), number of reference words.
Fewer than 1 000 reference words → the result is marked "NOT FOR DECISION".
Ember answers are cached in <work>/<approach>/<meeting>.json, so a rerun does not pay again.
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
import statistics
import time
import wave
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]
SETS = {  # meeting -> (spec module, media dir, work dir of build.py)
    "mtgA": ("spec", "corpus", "corpus"), "mtgB": ("spec", "corpus", "corpus"),
    "mtgC": ("spec_holdout", "corpus/holdout", "corpus-holdout"),
    "mtgD": ("spec_holdout", "corpus/holdout", "corpus-holdout"),
    "mtgE": ("spec_ho2", "corpus/ho2", "corpus-ho2"), "mtgF": ("spec_ho2", "corpus/ho2", "corpus-ho2"),
}
LEAD_S, GAP_S = 1.0, 0.55
MIN_WORDS_FOR_DECISION = 1000

# ---- normalisation --------------------------------------------------------------------------------------
UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if w != "_"}
SCALES = {"hundred": 100, "thousand": 1000}


def _numbers(tokens: list[str]) -> list[str]:
    """Number words → digits; consecutive numbers joined into one token ('four seven one six' → '4716')."""
    out, run = [], []          # run: digit strings of the current number sequence

    def flush():
        if run:
            out.append("".join(run))
            run.clear()

    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.isdigit():
            run.append(t)
            i += 1
            continue
        if t in UNITS or t in TENS:
            v = UNITS.get(t, TENS.get(t, 0))
            i += 1
            if t in TENS and i < len(tokens) and tokens[i] in UNITS and 0 < UNITS[tokens[i]] < 10:
                v += UNITS[tokens[i]]
                i += 1
            while i < len(tokens) and tokens[i] in SCALES:
                v *= SCALES[tokens[i]]
                i += 1
            run.append(str(v))
            continue
        flush()
        out.append(t)
        i += 1
    flush()
    return out


def norm_tokens(s: str) -> list[str]:
    s = (s or "").lower().replace("’", "'")
    s = re.sub(r"(?<=\d)[,.](?=\d)", "", s)          # 4,716 → 4716
    s = re.sub(r"[-–—/]", " ", s)
    s = re.sub(r"[^a-z0-9' ]+", " ", s).replace("'", "")
    return _numbers(s.split())


def raw_tokens(s: str) -> list[str]:
    return (s or "").split()


# ---- alignment ------------------------------------------------------------------------------------------
def align(ref: list[str], hyp: list[str]) -> list[tuple[int | None, int | None]]:
    """Levenshtein alignment: pairs (ref index | None, hyp index | None)."""
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        ri, row, prev = ref[i - 1], d[i], d[i - 1]
        for j in range(1, m + 1):
            row[j] = min(prev[j - 1] + (ri != hyp[j - 1]), prev[j] + 1, row[j - 1] + 1)
    i, j, out = n, m, []
    while i or j:
        if i and j and d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i and d[i][j] == d[i - 1][j] + 1:
            out.append((i - 1, None))
            i -= 1
        else:
            out.append((None, j - 1))
            j -= 1
    return out[::-1]


def wer(ref: list[str], hyp: list[str]) -> float:
    pairs = align(ref, hyp)
    e = sum(1 for r, h in pairs if r is None or h is None or ref[r] != hyp[h])
    return e / max(len(ref), 1)


def same_speaker(hyp: str, ref: str) -> bool:
    h, r = (hyp or "").strip().lower(), (ref or "").strip().lower()
    return bool(h) and (h == r or h == r.split()[0])


# ---- reference ------------------------------------------------------------------------------------------
def _spec(key: str):
    import importlib
    return importlib.import_module(f"hotmic.corpus.{SETS[key][0]}")


def reference(key: str, project: Path = PROJECT_DIR) -> dict:
    m = _spec(key).MEETINGS[key]
    work = project / "media" / "hotmic" / "work" / SETS[key][2]
    t, lines, timed = LEAD_S, [], True
    for i, (who, said, _ev) in enumerate(m["lines"]):
        wav, side = work / f"tts_{key}_{i:02d}.wav", work / f"tts_{key}_{i:02d}.txt"
        start = None
        if timed and wav.exists() and (not side.exists() or side.read_text().split("\n", 1)[-1] == said):
            with wave.open(str(wav)) as w:
                dur = w.getnframes() / w.getframerate()
            start = round(t, 3)
            t += dur + GAP_S
        else:
            timed = False
        lines.append({"speaker": who, "text": said, "start": start})
    total = round(t - GAP_S + GAP_S + 2.0, 3) if timed else None   # build.py: last end + gap + 2 s
    return {"dur": total, "key": key, "title": m["title"], "names": list(m["people"]), "lines": lines, "timed": timed,
            "media": project / "media" / "hotmic" / SETS[key][1] / f"{key}.mp4"}


# ---- scoring ----------------------------------------------------------------------------------------------
def score_lines(ref_lines: list[dict], segs: list[dict]) -> list[dict]:
    """Per reference line: errors (normalised; insertions go to the line of the previous reference word),
    words, words with the right speaker, start error. Raw WER is counted per meeting (see score())."""
    rt, rl = [], []
    for k, ln in enumerate(ref_lines):
        toks = norm_tokens(ln["text"])
        rt += toks
        rl += [k] * len(toks)
    ht, hs = [], []
    for k, s in enumerate(sorted(segs, key=lambda s: s["start"])):
        toks = norm_tokens(s["text"])
        ht += toks
        hs += [k] * len(toks)
    hsegs = sorted(segs, key=lambda s: s["start"])
    per = [{"words": 0, "errors": 0, "spk_ok": 0, "start_err": None} for _ in ref_lines]
    last = 0
    first_aligned = {}
    for r, h in align(rt, ht):
        if r is None:
            per[last]["errors"] += 1
            continue
        k = rl[r]
        last = k
        per[k]["words"] += 1
        if h is None:
            per[k]["errors"] += 1
            continue
        if rt[r] != ht[h]:
            per[k]["errors"] += 1
        if same_speaker(hsegs[hs[h]]["speaker"], ref_lines[k]["speaker"]):
            per[k]["spk_ok"] += 1
        first_aligned.setdefault(k, hs[h])
    for k, ln in enumerate(ref_lines):
        if ln.get("start") is not None and k in first_aligned:
            per[k]["start_err"] = abs(hsegs[first_aligned[k]]["start"] - ln["start"])
    return per


def _agg(rows: list[dict]) -> dict:
    w = sum(r["words"] for r in rows)
    st = [r["start_err"] for r in rows if r["start_err"] is not None]
    return {"wer": sum(r["errors"] for r in rows) / max(w, 1), "spk": sum(r["spk_ok"] for r in rows) / max(w, 1),
            "start_med": statistics.median(st) if st else None, "words": w, "lines": len(rows), "timed": len(st)}


def bootstrap(rows: list[dict], n: int = 2000, seed: int = 7) -> dict:
    rnd = random.Random(seed)
    wers, spks, meds = [], [], []
    for _ in range(n):
        s = [rows[rnd.randrange(len(rows))] for _ in rows]
        a = _agg(s)
        wers.append(a["wer"])
        spks.append(a["spk"])
        if a["start_med"] is not None:
            meds.append(a["start_med"])

    def ci(x):
        x = sorted(x)
        return (x[int(0.025 * len(x))], x[min(len(x) - 1, int(0.975 * len(x)))]) if x else (None, None)
    return {"wer": ci(wers), "spk": ci(spks), "start_med": ci(meds)}


def score(ref: dict, segs: list[dict]) -> dict:
    rows = score_lines(ref["lines"], segs)
    rraw = [t for ln in ref["lines"] for t in raw_tokens(ln["text"])]
    hraw = [t for s in sorted(segs, key=lambda s: s["start"]) for t in raw_tokens(s["text"])]
    return {"rows": rows, **_agg(rows), "wer_raw": wer(rraw, hraw), "raw_words": len(rraw),
            "raw_errors": round(wer(rraw, hraw) * len(rraw))}


# ---- running ------------------------------------------------------------------------------------------------
def run_one(ember, key: str, approach: str, work: Path, *, project: Path = PROJECT_DIR, call=None) -> dict:
    """Ember transcript of one ORIGINAL staged meeting (cached). call: injected for tests."""
    from . import transcribe as TR
    cache = Path(work) / approach / f"{key}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    ref = reference(key, project)
    t0 = time.time()
    res = (call or TR.run)(ember, ref["media"], ref["names"], approach=approach, work=Path(work) / "pieces" / key,
                           tag=f"hotmic-transcript-eval {approach}")
    out = {"key": key, "approach": approach, "segments": res["segments"], "usd": res["usd"], "calls": res["calls"],
           "wall_s": round(time.time() - t0, 1),
           "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def evaluate(results: dict[str, list[dict]], project: Path = PROJECT_DIR) -> dict:
    """results: approach -> [run_one outputs]. Returns per approach: per meeting + total + interval."""
    out = {}
    for appr, runs in results.items():
        per, rows, raw_e, raw_w = [], [], 0, 0
        for r in runs:
            ref = reference(r["key"], project)
            s = score(ref, r["segments"])
            rows += s["rows"]
            raw_e += s["raw_errors"]
            raw_w += s["raw_words"]
            per.append({"key": r["key"], **{k: v for k, v in s.items() if k != "rows"}, "usd": r["usd"],
                        "wall_s": r.get("wall_s"), "calls": len(r["calls"]), "segments": len(r["segments"])})
        total = _agg(rows)
        out[appr] = {"meetings": per, "total": {**total, "wer_raw": raw_e / max(raw_w, 1), "raw_words": raw_w,
                                                "usd": sum(p["usd"] for p in per),
                                                "wall_s": sum(p["wall_s"] or 0 for p in per)},
                     "ci": bootstrap(rows) if rows else {},
                     "for_decision": total["words"] >= MIN_WORDS_FOR_DECISION}
    return out


def _f(x, pct=True):
    if x is None:
        return "—"
    return f"{100 * x:.1f} %" if pct else f"{x:.2f} s"


def markdown(ev: dict, note: str = "") -> str:
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    md = ["# Hot Mic transcript — measurement on the staged meetings", "",
          f"Written {at} by `python -m hotmic transcript-eval`. Recordings: the ORIGINAL staged meetings "
          "(macOS TTS voices, not live people). Reference: the script lines of `hotmic/corpus/spec*.py`. "
          "Ember: Muse Ember via the Meta Model API.", ""]
    if note:
        md += [note, ""]
    for appr, e in ev.items():
        t, ci = e["total"], e["ci"]
        flag = "" if e["for_decision"] else f" — **NOT FOR DECISION** ({t['words']} reference words < 1 000)"
        md += [f"## Approach `{appr}`{flag}", "",
               "| meeting | ref words | WER raw | WER norm | speaker right | start err (median) | lines timed | "
               "calls | Ember $ | wall s |", "|---|---|---|---|---|---|---|---|---|---|"]
        for p in e["meetings"]:
            md.append(f"| {p['key']} | {p['words']} | {_f(p['wer_raw'])} | {_f(p['wer'])} | {_f(p['spk'])} | "
                      f"{_f(p['start_med'], False)} | {p['timed']}/{p['lines']} | {p['calls']} | {p['usd']:.5f} | "
                      f"{p['wall_s']} |")
        md.append(f"| **total** | {t['words']} | {_f(t['wer_raw'])} | {_f(t['wer'])} | {_f(t['spk'])} | "
                  f"{_f(t['start_med'], False)} | {t['timed']}/{t['lines']} | | {t['usd']:.5f} | {t['wall_s']:.1f} |")
        if ci:
            md += ["", f"95 % bootstrap over reference lines: WER norm {_f(ci['wer'][0])}–{_f(ci['wer'][1])} · "
                       f"speaker right {_f(ci['spk'][0])}–{_f(ci['spk'][1])} · start err median "
                       f"{_f(ci['start_med'][0], False)}–{_f(ci['start_med'][1], False)}"]
        md.append("")
    return "\n".join(md)


def main(approaches: list[str], meetings: list[str], work: Path, out: Path | None, ember=None, echo=print,
         note: str = "") -> dict:
    results = {}
    for appr in approaches:
        results[appr] = []
        for key in meetings:
            r = run_one(ember, key, appr, work)
            results[appr].append(r)
            echo(f"{appr} {key}: {len(r['segments'])} lines, ${r['usd']:.5f}, {r.get('wall_s')} s")
    ev = evaluate(results)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(markdown(ev, note))
        (Path(out).with_suffix(".json")).write_text(json.dumps(
            {a: {k: v for k, v in e.items()} for a, e in ev.items()}, indent=1, default=str))
    for appr, e in ev.items():
        t, ci = e["total"], e["ci"]
        echo(f"{appr}: WER raw {_f(t['wer_raw'])} norm {_f(t['wer'])} [{_f(ci['wer'][0])}–{_f(ci['wer'][1])}] · "
             f"speaker {_f(t['spk'])} [{_f(ci['spk'][0])}–{_f(ci['spk'][1])}] · start err med "
             f"{_f(t['start_med'], False)} · {t['words']} words{'' if e['for_decision'] else ' · NOT FOR DECISION'}"
             f" · ${t['usd']:.5f}")
    return ev
