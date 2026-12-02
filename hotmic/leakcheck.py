"""Leak check of an exported page: does anything of the ORIGINAL meeting travel in the export?

    python -m hotmic leak-check <export folder> --report <report.json of the original> [--out leak-check.txt]

check(texts, rep) -> {"leaks": [...], "excluded": [...]}; exit code 1 of the CLI when there is a leak.

The rule (what is a leak, from the values of the findings of the original report):
1. Letter pieces: a piece of 4+ characters of a value (letters, or letters mixed with digits) is a leak when it stands
   as a word of its own or touches the edge of a word (the start or the end) on at least one side. A piece strictly
   inside a longer word, with a letter or a digit on both sides, is not ("oppe" in "dropped").
2. Digits: a run of 5+ digits of the value is a leak wherever it stands, even inside a longer number. Four digits of the
   value are a leak only as a number of their own (not inside a longer number) with a label word within 30 characters
   (card, password, pin, passcode, key, token, secret, code, account, ending). Digits of the value are taken without
   spaces and hyphens, and so are the digits of the text.
3. The whole value (as written, without spaces, letters and digits only), the evidence of a finding, a line of the rough
   transcript of the original, what the re-check heard (mask_check.log[].heard) and what it read on the screen
   (mask_check.log[].seen[].readable; handled as a value, so its pieces follow rules 1 and 2) are leaks wherever they stand.
4. A match that the rule lets pass is not swallowed: it is listed as excluded, with the match, its place, 20 characters
   around it and the reason ("inside a word", "not standalone", "no label nearby").

Thresholds: a value shorter than 4 characters and a phrase (evidence, a rough line, a heard line) shorter than 8 characters
are not looked for - shorter ones give false alarms on service words. The page's own <style> and the notes.json key "field" are not content.
A leak is reported by its place only, never by its text: the check does not repeat a secret.
"""
from __future__ import annotations

import html as _html
import re
import sys
from pathlib import Path

MIN_PIECE = 4          # letter and digit pieces of a value
MIN_DIGIT_RUN = 5      # a run of this many digits of the value leaks anywhere
MIN_PHRASE = 8         # evidence / rough transcript line / heard line
LABELS = ("card", "password", "pin", "passcode", "key", "token", "secret", "code", "account", "ending")
LABEL_WINDOW = 30
CONTEXT = 20
SUFFIXES = (".html", ".json", ".txt")
OUT_NAME = "leak-check.txt"

LABEL_RE = re.compile(r"(?<![A-Za-z])(?:%s)s?(?![A-Za-z])" % "|".join(LABELS), re.I)
STYLE_RE = re.compile(r"<style\b.*?</style>", re.S | re.I)
STRUCTURAL = ('"field":',)                                  # a key of notes.json, not content
DIGITS = "0123456789"
DIGIT_TOKEN = re.compile(r"[0-9](?:[  \-]{0,2}[0-9])*")


def touches_word_boundary(text: str, i: int, j: int) -> bool:
    """The piece text[i:j] stands at the start or at the end of a word (or is a word)."""
    return i == 0 or not text[i - 1].isalnum() or j == len(text) or not text[j].isalnum()


def _blank(text: str) -> str:
    """The text without what is not content, same length (so places stay true)."""
    text = STYLE_RE.sub(lambda m: " " * len(m.group()), text)
    for s in STRUCTURAL:
        text = text.replace(s, " " * len(s))
    return text


def _lower(text: str) -> str:
    return "".join(c.lower() if len(c.lower()) == 1 else c for c in text)      # same length as the text


def _alnum(s: str) -> str:
    return "".join(c for c in (s or "").lower() if c.isalnum())


def _digit_runs(value: str) -> list[str]:
    return re.findall(r"[0-9]+", re.sub(r"[  \-]", "", value or ""))


def _grams(items, n: int) -> set[str]:
    return {r[i:i + n] for r in items for i in range(len(r) - n + 1)}


def _finditer_overlapping(low: str, piece: str):
    k = low.find(piece)
    while k != -1:
        yield k
        k = low.find(piece, k + 1)


def _phrase_re(phrase: str):
    words = (phrase or "").split()
    if len(" ".join(words)) < MIN_PHRASE:
        return None
    return re.compile(r"\s+".join(re.escape(w) for w in words), re.I)


def _sources(rep: dict):
    """(label of the source, phrase or value) of everything that must not travel."""
    phrases, values = [], []
    for i, f in enumerate(rep.get("findings") or []):
        kind = f.get("kind") or "finding"
        values.append((f"finding:{kind}", f.get("value") or ""))
        phrases.append((f"evidence:{kind}", f.get("evidence") or ""))
    for i, row in enumerate(rep.get("transcript") or []):
        phrases.append((f"transcript:{i}", row.get("said") or ""))
    for e in (rep.get("mask_check") or {}).get("log") or []:
        for j, h in enumerate(e.get("heard") or []):
            phrases.append((f"heard:{e.get('round')}.{j}", h.get("said") or ""))
            for v in h.get("values") or []:
                values.append((f"heard-value:{e.get('round')}.{j}", str(v)))
        for j, seen in enumerate(e.get("seen") or []):          # what the re-look still read on a frame of the clean copy
            for v in seen.get("readable") or []:
                values.append((f"seen-readable:{e.get('round')}.{j}", str(v)))
    return values, phrases


def _merge(spans):
    """[(start, end, tag...)] -> merged [(start, end, set of tags)]."""
    out = []
    for s, e, *tags in sorted(spans, key=lambda x: (x[0], x[1])):
        if out and s < out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
            out[-1][2].update(tags)
        else:
            out.append([s, e, set(tags)])
    return out


def _digit_hits(text, runs_by_source):
    """Digit rules for one text. Returns (leak spans, excluded spans); a span is (start, end, tag, reason)."""
    leaks, excl = [], []
    g5 = {}
    g4 = {}
    for src, runs in runs_by_source:
        for g in _grams(runs, MIN_DIGIT_RUN):
            g5.setdefault(g, src)
        for g in _grams(runs, MIN_PIECE):
            g4.setdefault(g, src)
    if not g4:
        return leaks, excl
    # 5+ digits, spaces and hyphens between digits do not count
    for m in DIGIT_TOKEN.finditer(text):
        offs = [k for k in range(m.start(), m.end()) if text[k] in DIGITS]
        d = "".join(text[k] for k in offs)
        for i in range(len(d) - MIN_DIGIT_RUN + 1):
            src = g5.get(d[i:i + MIN_DIGIT_RUN])
            if src:
                leaks.append((offs[i], offs[i + MIN_DIGIT_RUN - 1] + 1, "digit-run", src))
    # 4 digits: a number of their own with a label near it
    for m in re.finditer(r"[0-9]+", text):
        run = m.group()
        hit = [i for i in range(len(run) - MIN_PIECE + 1) if run[i:i + MIN_PIECE] in g4]
        if not hit:
            continue
        if len(run) == MIN_PIECE:
            src = g4[run]
            near = text[max(0, m.start() - LABEL_WINDOW):m.start()] + " " + text[m.end():m.end() + LABEL_WINDOW]
            if LABEL_RE.search(near):
                leaks.append((m.start(), m.end(), "digits-with-label", src))
            else:
                excl.append((m.start(), m.end(), "digits", "no label nearby"))
        else:
            excl.append((m.start() + hit[0], m.start() + hit[-1] + MIN_PIECE, "digits", "not standalone"))
    return leaks, excl


def _check_text(text: str, values, phrases) -> tuple[list, list]:
    """Leak spans and excluded spans of one text (positions in `text`)."""
    text = _blank(text)
    low = _lower(text)
    leaks: list[tuple] = []
    excl: list[tuple] = []
    # 3. whole value (as written / without spaces / letters and digits only) and whole phrases, wherever
    for src, v in values:
        if len(_alnum(v)) < MIN_PIECE:
            continue
        for variant in {v.strip(), "".join(v.split()), "".join(c for c in v if c.isalnum())}:
            for k in _finditer_overlapping(low, _lower(variant)) if variant else ():
                leaks.append((k, k + len(variant), "value", src))
    for src, ph in phrases:
        rx = _phrase_re(ph)
        if rx:
            for m in rx.finditer(text):
                leaks.append((m.start(), m.end(), "phrase", src))
    # 1. letter pieces
    pieces: dict[str, str] = {}
    for src, v in values:
        a = _alnum(v)
        for n in range(MIN_PIECE, len(a) + 1):
            for i in range(len(a) - n + 1):
                p = a[i:i + n]
                if any(c.isalpha() for c in p):
                    pieces.setdefault(p, src)
    for p, src in pieces.items():
        for k in _finditer_overlapping(low, p):
            if touches_word_boundary(text, k, k + len(p)):
                leaks.append((k, k + len(p), "letters", src))
            else:
                excl.append((k, k + len(p), "letters", "inside a word"))
    # 2. digits
    runs = [(src, _digit_runs(v)) for src, v in values if len(_alnum(v)) >= MIN_PIECE]
    dl, de = _digit_hits(text, runs)
    leaks += dl
    excl += de
    return leaks, excl


def check(texts: dict[str, str], rep: dict) -> dict:
    """texts: name -> content of every exported text file. rep: the report.json of the ORIGINAL.

    leaks: [{"file", "pos", "len", "rules", "sources"}] - where, never what.
    excluded: [{"file", "pos", "match", "context", "rule", "why"}] - matches the rule lets pass, with 20 characters around.
    """
    values, phrases = _sources(rep)
    leaks_out, excl_out = [], []
    for name in sorted(texts):
        raw = texts[name]
        leaks, excl = _check_text(raw, values, phrases)
        un = _html.unescape(raw)
        if un != raw:                                    # phrases and values written as html entities (don&#x27;t)
            ul, _ = _check_text(un, values, phrases)
            seen = {src for _, _, r, src in leaks if r in ("phrase", "value")}
            for tag, grp in _group_by_source(ul).items():
                if tag not in seen:
                    leaks_out.append({"file": f"{name} (html-unescaped)", "pos": grp[0], "len": grp[1] - grp[0],
                                      "rules": [grp[2]], "sources": [tag]})
        merged = _merge([(s, e, r, src) for s, e, r, src in leaks])
        shown = _blank(raw)
        for s, e, tags in merged:
            leaks_out.append({"file": name, "pos": s, "len": e - s,
                              "rules": sorted({t for t in tags if t in ("letters", "digit-run", "digits-with-label",
                                                                          "value", "phrase")}),
                              "sources": sorted({t for t in tags if ":" in t})})
        for s, e, tags in _merge([(s, e, why_rule, why) for s, e, why_rule, why in excl]):
            if any(s < le and ls < e for ls, le, _ in merged):      # a longer or touching match is a leak
                continue
            ctx = _context(shown, s, e, [(ls, le) for ls, le, _ in merged])
            rule = sorted(t for t in tags if t in ("letters", "digits"))[0]
            why = sorted(t for t in tags if t not in ("letters", "digits"))[0]
            excl_out.append({"file": name, "pos": s, "match": shown[s:e], "context": ctx, "rule": rule, "why": why})
    return {"leaks": leaks_out, "excluded": excl_out}


def _group_by_source(spans) -> dict:
    """First span of each source among the whole-value / whole-phrase leaks: {source: (start, end, rule)}."""
    out = {}
    for s, e, r, src in sorted(spans):
        if r in ("phrase", "value"):
            out.setdefault(src, (s, e, r))
    return out


def _context(text: str, s: int, e: int, leak_spans) -> str:
    """CONTEXT characters on each side of the match; anything in it that is a leak is hidden."""
    a, b = max(0, s - CONTEXT), min(len(text), e + CONTEXT)
    chars = list(text[a:b])
    for ls, le in leak_spans:
        for k in range(max(ls, a), min(le, b)):
            chars[k - a] = "#"
    s2, e2 = s - a, e - a
    one = lambda x: re.sub(r"\s", " ", "".join(x))                      # noqa: E731
    return f"{one(chars[:s2])}[{one(chars[s2:e2])}]{one(chars[e2:])}"


def read_folder(folder: Path, skip: set[Path] = frozenset()) -> dict[str, str]:
    folder = Path(folder)
    out = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.suffix.lower() in SUFFIXES and p.name != OUT_NAME and p.resolve() not in skip:
            out[str(p.relative_to(folder))] = p.read_text(errors="ignore")
    return out


def format_result(res: dict, folder: Path, report: Path, names: list[str]) -> str:
    lines = [f"leak-check of {Path(folder).name}: original report {report.parent.name}/{report.name}; "
             f"{len(names)} text files checked ({', '.join(names)})",
             f"leaks: {len(res['leaks'])}   excluded: {len(res['excluded'])}"]
    for lk in res["leaks"]:
        lines.append(f"LEAK  {lk['file']}:{lk['pos']} (+{lk['len']})  rule={','.join(lk['rules'])}  "
                     f"source={','.join(lk['sources'])}")
    for ex in res["excluded"]:
        lines.append(f"EXCLUDED  match «{ex['match']}"  f"» — {ex['file']}:{ex['pos']} — "
                     f"around «{ex['context']}» — not a leak: {ex['why']}")
    if not res["leaks"]:
        lines.append("no leak found")
    return "\n".join(lines) + "\n"


def run(folder: Path, report: Path, out: Path | None = None) -> int:
    import json
    folder, report = Path(folder), Path(report)
    out = Path(out) if out else folder / OUT_NAME
    rep = json.loads(report.read_text())
    texts = read_folder(folder, skip={out.resolve()})
    res = check(texts, rep)
    text = format_result(res, folder, report, sorted(texts))
    out.write_text(text)
    sys.stdout.write(text)
    return 1 if res["leaks"] else 0
