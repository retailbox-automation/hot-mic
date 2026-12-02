"""The recap that goes to the client with the clean copy: written by Muse Ember from the CLEAN copy only
(after the mask and its re-check), then checked by code before it is attached.

    python -m hotmic recap <clean.mp4> --report <report.json>      # for a check folder that is already made
    python -m hotmic check <file.mp4> --recap                      # as the last step of a check

One Ember call: the clean mp4 (picture and sound in one input) → 4–6 short lines in English. The code then
withholds the recap if any rule below fires; a withheld recap is never attached and its text is not stored:
- the value of any finding of the report (compared as digits and as a normalised string);
- a run of 13–19 digits that passes Luhn;
- a password / passcode / PIN word followed by a value;
- a known key format (the rules of verify.py);
- 2+ significant words heard only in muted talk (a guest away, the cut tail): "recap withheld: mentions muted talk".
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from ember_core import EmberClient, text, video

from .verify import NUMBER_WORDS, check_key, digit_runs, luhn_ok

SCHEMA = {
    "type": "object",
    "properties": {"lines": {"type": "array", "items": {"type": "string"}, "minItems": 4, "maxItems": 6,
                             "description": "4 to 6 short lines in plain English for the client"}},
    "required": ["lines"],
}

PROMPT = """This is a meeting recording that has been cleaned before it is sent to the client: some audio is muted,
some screen areas are blurred and the end may be cut. Watch and listen to the whole clip.

Write a recap for the client in 4 to 6 short lines of plain English: what was discussed, what was decided,
and the next steps. One fact per line, no greeting, no sign-off.

Rules:
- Use only what is actually seen or heard in this clip. Do not invent decisions, dates, names or numbers.
- Never write a card number, a password, a PIN, a passcode, an API key, a token or any other secret value,
  even partly. Do not describe muted or blurred parts.
- If something was not decided, do not say it was.
- The client reads this. Leave out what the hosts say only among themselves: anything said while a guest has
  dropped, is reconnecting or has left, asides such as "don't mention ...", and talk about internal pricing,
  staffing or estimates."""

PASSWORD_WORD = re.compile(r"(?i)\b(pass(?:word|code|phrase)|pin)s?\b")
COPULA = re.compile(r"(?i)^\s*(?:(?:(?:is|was|of|reads|read|spelled|set\s+to)\b|[=:])\s*)*")
NOT_A_VALUE = {"reset", "recovery", "link", "email", "change", "changes", "changed", "manager", "policy", "field",
               "prompt", "rotation", "hidden", "redacted", "removed", "muted", "blurred", "protected"}


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def finding_value_hits(recap: str, findings: list[dict]) -> list[str]:
    """Kinds of the findings whose value is in the recap: as digits (number words count) and as a normalised
    string. Values shorter than 4 digits / 4 characters are skipped (they match everyday text)."""
    runs = digit_runs(recap)
    flat = _norm(recap)
    hits = []
    for f in findings:
        v = f.get("value") or ""
        digits = "".join(digit_runs(v))
        n = _norm(v)
        by_digits = len(digits) >= 4 and any(digits in r for r in runs)
        by_string = len(n) >= 4 and n in flat
        if by_digits or by_string:
            hits.append(f.get("kind") or "finding")
    return hits


def luhn_hit(recap: str) -> bool:
    """Any 13–19 digit window of a digit run (digits or number words) that passes Luhn."""
    for r in digit_runs(recap):
        for n in range(13, min(19, len(r)) + 1):
            for i in range(len(r) - n + 1):
                if luhn_ok(r[i:i + n]):
                    return True
    return False


def _looks_like_value(tok: str, rest: str) -> bool:
    t = tok.strip("\"'“”‘’.,;:!?()[]")
    if not t:
        return False
    if tok[:1] in "\"'“‘" and len(t) >= 3:
        return True                                       # a quoted value
    words = re.findall(r"[A-Za-z]+", rest)[:4]
    if t.lower() in NUMBER_WORDS and sum(w.lower() in NUMBER_WORDS for w in words) >= 3:
        return True                                       # said as number words: 'four three two one'
    if len(t) < 3 or t.lower() in NOT_A_VALUE:
        return False
    return bool(re.search(r"\d", t) or re.search(r"[A-Za-z][-_@#$%&*+=!][A-Za-z0-9]", t)
                or re.search(r"[a-z][A-Z]|[A-Z]{2,}[a-z]*\d", t))


def password_hit(recap: str) -> bool:
    """A password / passcode / PIN word with a value right after it ('password is Copper-Field-31', 'PIN 4321')."""
    for m in PASSWORD_WORD.finditer(recap):
        rest = recap[m.end():]
        rest = rest[COPULA.match(rest).end():]
        tok = rest.split()[0] if rest.split() else ""
        if _looks_like_value(tok, rest):
            return True
    return False


STOPWORDS = set("""a an the and or but if then so to of in on at by for from with about as into over under up out off
is are was were be been being am do does did done have has had will would shall should can could may might must
i me my we us our you your he him his she her it its they them their this that these those there here what which who
whom whose when where why how all any both each few more most other some such no not only own same than too very
just now also again once okay ok yes yeah right well oh thanks thank sorry bye hi hello please let lets get got go
going im ill ive id were well youre theyre shes hes its thats dont didnt cant wont isnt arent next step steps
said say says one two three four five six seven eight nine ten first""".split())


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def _words(s: str) -> list[str]:
    return [_stem(w) for w in (re.sub(r"[’']", "", x) for x in re.findall(r"[A-Za-z’']+", (s or "").lower()))
            if len(w) >= 3 and w not in STOPWORDS]


def muted_spans(rep: dict) -> list[tuple[float, float]]:
    """Talk that does not reach the client by design: a guest away (mask "away") and the cut tail."""
    m = rep.get("mask") or {}
    spans = [(float(a), float(b)) for a, b in m.get("away") or []]
    if m.get("cut_at") is not None:
        spans.append((float(m["cut_at"]), float(rep.get("duration") or m["cut_at"]) + 1.0))
    return spans


def muted_words(rep: dict) -> set[str]:
    """Significant words heard ONLY inside muted spans. The transcript is per audio window (start time t, ~10 s);
    a word's time is estimated by its position in the window's text, spread over the window."""
    spans = muted_spans(rep)
    rows = sorted(rep.get("transcript") or [], key=lambda r: float(r.get("t", 0)))
    if not spans or not rows:
        return set()
    dur = float(rep.get("duration") or 0)
    inside, outside = set(), set()
    for k, r in enumerate(rows):
        a = float(r["t"])
        b = min(a + 10.0, dur) if dur else a + 10.0
        allw = re.findall(r"[A-Za-z’']+", (r.get("said") or "").lower())
        n = max(len(allw), 1)
        for i, raw in enumerate(allw):
            w = _stem(re.sub(r"[’']", "", raw))
            if len(w) < 3 or w in STOPWORDS:
                continue
            t = a + (b - a) * (i + 0.5) / n
            (inside if any(x <= t <= y for x, y in spans) else outside).add(w)
    return inside - outside


def muted_talk_hit(recap: str, rep: dict, at_least: int = 2) -> bool:
    """The recap repeats at least `at_least` distinct significant words heard only in muted talk."""
    mw = muted_words(rep)
    return len(mw & set(_words(recap))) >= at_least if mw else False


def key_hit(recap: str) -> bool:
    ok, _ = check_key(recap, recap)
    return ok


def screen(recap: str, rep: dict) -> list[str]:
    """Reasons to withhold the recap (empty = it may be attached). No reason quotes a value."""
    reasons = []
    kinds = finding_value_hits(recap, rep.get("findings") or [])
    if kinds:
        reasons.append("contains the value of a finding (" + ", ".join(sorted(set(kinds))) + ")")
    if luhn_hit(recap):
        reasons.append("contains a 13–19 digit number that passes Luhn")
    if password_hit(recap):
        reasons.append("contains a password/passcode/PIN word with a value after it")
    if key_hit(recap):
        reasons.append("contains a known key format")
    if muted_talk_hit(recap, rep):
        reasons.append("mentions muted talk")
    return reasons


def ready(rep: dict) -> str | None:
    """Why a recap must not be written for this report yet (None = it may)."""
    if not rep.get("clean_copy"):
        return "no clean copy (the recap is written only from the clean copy)"
    mc = rep.get("mask_check")
    if not mc:
        return "the clean copy was not re-checked"
    if not mc.get("clean_of_secrets"):
        return "the re-check of the clean copy is not clean"
    return None


def write(ember: EmberClient, clean: Path, rep: dict, *, max_tokens: int = 900) -> dict:
    """One Ember call on the clean copy, then the code check. Returns the dict stored as rep["recap"]."""
    clean = Path(clean)
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    why = ready(rep)
    if why:
        return {"attached": False, "withheld": [why], "lines": [], "usd": 0.0, "source": clean.name, "at": at}
    if rep.get("clean_copy") and clean.name != rep["clean_copy"]:
        return {"attached": False, "withheld": [f"{clean.name} is not the clean copy of this report"], "lines": [],
                "usd": 0.0, "source": clean.name, "at": at}
    r = ember.chat([text(PROMPT), video(clean)], schema=SCHEMA, schema_name="hot_mic_recap", max_tokens=max_tokens,
                   temperature=0, tag=f"hotmic-recap {clean.name}", prompt_cache_key="hotmic-recap-v1")
    lines = [str(x).strip() for x in ((r.data or {}).get("lines") or []) if str(x).strip()]
    reasons = screen("\n".join(lines), rep)
    if not lines:
        reasons.append("Ember returned no recap lines")
    elif not 4 <= len(lines) <= 6:
        reasons.append(f"{len(lines)} lines instead of 4–6")
    out = {"attached": not reasons, "withheld": reasons, "lines": [] if reasons else lines,
           "usd": float(r.usd or 0.0), "call_id": r.call_id, "source": clean.name, "at": at,
           "by": "Muse Ember (from the clean copy)"}
    return out


def attached(rep: dict) -> list[str]:
    """The recap lines that go out with the clean copy, or [] (none written, or withheld)."""
    rc = rep.get("recap") or {}
    return list(rc.get("lines") or []) if rc.get("attached") and not rc.get("withheld") else []


def withheld_line(rep: dict) -> str:
    rc = rep.get("recap") or {}
    return ("recap withheld: " + "; ".join(rc["withheld"])) if rc.get("withheld") else ""


def recap_folder(clean: Path, report: Path, ember: EmberClient, echo=print) -> dict:
    """`python -m hotmic recap`: add a recap to a check folder that is already made (report.json next to it),
    then rewrite recipient-report.txt and report.html / index.html of that folder."""
    import json

    from .app import page as PG
    report = Path(report).resolve()
    rep = json.loads(report.read_text())
    rep["recap"] = write(ember, Path(clean), rep)
    folder = report.parent
    report.write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    (folder / "recipient-report.txt").write_text(PG.recipient_report(rep))
    if (folder / "report.html").exists():
        (folder / "report.html").write_text(PG.render(rep, mode="report"))
    lines = attached(rep)
    if lines:
        echo("Recap (written by Muse Ember from the clean copy):")
        for x in lines:
            echo(f"  {x}")
    else:
        echo(withheld_line(rep))
    echo(f"Ember ${rep['recap']['usd']:.5f} · {report}")
    return rep
