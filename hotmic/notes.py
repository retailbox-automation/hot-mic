"""Meeting notes from the CLEAN copy, checked by code field by field before anything leaves.

    python -m hotmic notes <clean.mp4> --report <report.json> [--out DIR]   # notes.json (+ recipient-report.txt)
    python -m hotmic check <file.mp4> --notes                               # as the last step of a check

One Ember call on the clean mp4 (picture and sound in one input) returns the recap, the decisions and the action
items. Nothing of the original recording's rough transcript (report["transcript"]) goes into that call or into
notes.json; the code uses it only to check what came back:
- every recap / decision / action item goes through notes.screen() = recap.screen() (values of findings, Luhn numbers, a password
  word with a value, key formats, words heard only in muted talk) plus any 4+ character piece of a finding value
  and any 4 words in a row of muted original talk, a finding's evidence or a leaked re-check line. A field that
  fires is withheld: {field, reason}, its text is not kept;
- an owner must be a participant of the meeting (participant timeline of the report); anyone else → "unassigned";
- a due date is kept only if its words were heard in the unmuted part of the recording; otherwise null.

notes.json: {recap: [lines], decisions: [str], action_items: [{owner, task, due}], withheld: [{field, reason}],
             check: {passed, reasons}}. The recap is also stored as rep["recap"] (same shape as before).
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
from pathlib import Path

from ember_core import EmberClient, text, video

from . import mask as M
from . import recap as RC
from .verify import away_windows, digit_runs

UNASSIGNED = "unassigned"

SCHEMA = {
    "type": "object",
    "properties": {
        "recap": {"type": "array", "items": {"type": "string"}, "minItems": 4, "maxItems": 6,
                  "description": "4 to 6 short lines in plain English for the client"},
        "decisions": {"type": "array", "items": {"type": "string"},
                      "description": "only what the participants actually agreed on; empty if nothing was decided"},
        "action_items": {"type": "array", "items": {"type": "object", "properties": {
            "owner": {"type": "string", "description": "a participant's name as said or shown, or 'unassigned'"},
            "task": {"type": "string"},
            "due": {"type": ["string", "null"], "description": "only if a time was said, else null"}},
            "required": ["owner", "task", "due"]}},
    },
    "required": ["recap", "decisions", "action_items"],
}

PROMPT = """This is a meeting recording that has been cleaned before it is sent to the client: some audio is muted,
some screen areas are blurred and the end may be cut. Watch and listen to the whole clip.

Return meeting notes for the client:
- recap: 4 to 6 short lines of plain English: what was discussed. One fact per line, no greeting.
- decisions: only what the participants clearly agreed on in this clip. Empty list if nothing was decided.
- action_items: only tasks someone said they or another participant will do. owner = the participant's name as
  said or shown on their video tile ({participants}), or "unassigned" if nobody was named. due = only the time
  that was said ("Friday", "next week"), otherwise null.

Rules:
- Use only what is actually seen or heard in this clip. Do not invent decisions, tasks, owners, dates or numbers.
- Never write a card number, a password, a PIN, a passcode, an API key, a token or any other secret value,
  even partly. Do not describe muted or blurred parts.
- The client reads this. Leave out what the hosts say only among themselves: anything said while a guest has
  dropped, is reconnecting or has left, asides such as "don't mention ...", and talk about internal pricing,
  staffing or estimates."""

DUE_FILLER = {"by", "on", "the", "at", "of", "end", "before", "after", "until", "this", "next", "in", "a", "an"}


def participants(rep: dict) -> list[str]:
    """Names of the people in the call, from the participant timeline (tiles), title-cased, in order of appearance."""
    out = []
    for e in (rep.get("exit") or {}).get("timeline") or []:
        n = " ".join(w.capitalize() for w in (e.get("name") or "").split())
        if n and n not in out:
            out.append(n)
    return out


def match_owner(owner: str, people: list[str]) -> str:
    """The participant the owner names (full, first or last name, case-insensitive), else 'unassigned'."""
    o = " ".join(re.findall(r"[a-z]+", (owner or "").lower()))
    if not o:
        return UNASSIGNED
    hits = []
    for p in people:
        parts = p.lower().split()
        if o == p.lower() or o in parts:
            hits.append(p)
    return hits[0] if len(hits) == 1 else UNASSIGNED


def with_away(rep: dict) -> dict:
    """The report with mask["away"] filled from the participant timeline when an older check did not store it:
    hosts' talk while the guest was away never belongs in the notes."""
    r = copy.deepcopy(rep)
    m = r.setdefault("mask", {})
    if "away" not in m:
        m["away"] = M.plan([], None, float(r.get("duration") or 0), *(r.get("frame") or [1280, 720]),
                           away=away_windows((r.get("exit") or {}).get("timeline") or [])).away
    return r


def _tokens(s: str) -> list[str]:
    return [RC._stem(w) for w in re.findall(r"[a-z0-9]+", (s or "").lower())]


def heard_unmuted(rep: dict) -> set[str]:
    """Every word (stemmed) of the original's rough transcript whose estimated time is outside muted talk."""
    spans = RC.muted_spans(rep)
    dur = float(rep.get("duration") or 0)
    out = set()
    for r in rep.get("transcript") or []:
        a = float(r.get("t", 0))
        b = min(a + 10.0, dur) if dur else a + 10.0
        ws = re.findall(r"[A-Za-z0-9]+", (r.get("said") or "").lower())
        for i, w in enumerate(ws):
            t = a + (b - a) * (i + 0.5) / max(len(ws), 1)
            if not any(x <= t <= y for x, y in spans):
                out.add(RC._stem(w))
    return out


def due_heard(due: str, rep: dict, heard: set[str] | None = None) -> bool:
    words = [w for w in _tokens(due) if w not in DUE_FILLER]
    heard = heard_unmuted(rep) if heard is None else heard
    return bool(words) and all(w in heard for w in words)


CHUNK = 4      # any piece of a planted secret value of 4+ characters (letters/digits, spaces ignored)
QUOTE = 4      # any 4 words in a row of the original's muted talk, a finding's evidence or a leaked re-check line


def _alnum(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def secret_chunk_hit(txt: str, rep: dict) -> bool:
    """A piece of 4+ characters of a confirmed finding value is in the text: compared without spaces or punctuation, and
    as digits (number words count)."""
    flat = _alnum(txt)
    runs = digit_runs(txt)
    for f in [f for f in rep.get("findings") or [] if f.get("confirmed")]:     # the secrets, not rejected look-alikes
        v = _alnum(f.get("value"))
        d = "".join(digit_runs(f.get("value") or ""))
        if any(v[i:i + CHUNK] in flat for i in range(len(v) - CHUNK + 1)):
            return True
        if any(d[i:i + CHUNK] in r for i in range(len(d) - CHUNK + 1) for r in runs):
            return True
    return False


def _seq(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def _grams(ws: list[str], n: int = QUOTE) -> set[tuple[str, ...]]:
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def quoted_sources(rep: dict) -> set[tuple[str, ...]]:
    """4-word runs that must never be repeated: the evidence of every finding, what the re-check still heard in a
    round that leaked, and the original's rough transcript inside muted talk (cut tail, guest away, muted secrets) —
    minus what the final, clean re-check round heard: that is audible in the copy that is sent."""
    out: set[tuple[str, ...]] = set()
    evidence: set[tuple[str, ...]] = set()
    for f in rep.get("findings") or []:
        evidence |= _grams(_seq(f.get("evidence")))
    log = (rep.get("mask_check") or {}).get("log") or []
    for e in log:
        if e.get("leaks"):
            for h in e.get("heard") or []:
                out |= _grams(_seq(h.get("said")))
    spans = RC.muted_spans(rep) + [tuple(x) for x in (rep.get("mask") or {}).get("mute") or []]
    dur = float(rep.get("duration") or 0)
    for r in rep.get("transcript") or []:
        a = float(r.get("t", 0))
        b = min(a + 10.0, dur) if dur else a + 10.0
        ws = _seq(r.get("said"))
        run: list[str] = []
        for i, w in enumerate(ws):
            t = a + (b - a) * (i + 0.5) / max(len(ws), 1)
            if any(x <= t <= y for x, y in spans):
                run.append(w)
            else:
                out |= _grams(run)
                run = []
        out |= _grams(run)
    if log and not log[-1].get("leaks") and (rep.get("mask_check") or {}).get("clean_of_secrets"):
        # what the final clean round still heard around the mutes is audible in the copy that is sent: not muted
        for h in log[-1].get("heard") or []:
            out -= _grams(_seq(h.get("said")))
    return out | evidence                     # a finding's own words stay blocked even where they are audible


def screen(txt: str, rep: dict, quoted: set | None = None) -> list[str]:
    """recap.screen() plus the stricter notes rules: pieces of secret values and quotes of muted/secret text."""
    why = RC.screen(txt, rep)
    if secret_chunk_hit(txt, rep) and not any("value of a finding" in w for w in why):
        why.append("contains a piece of a finding value")
    q = quoted_sources(rep) if quoted is None else quoted
    if _grams(_seq(txt)) & q:
        why.append("quotes muted or secret talk of the original")
    return why


def check(raw: dict, rep: dict) -> dict:
    """The code check of every field. raw: what Ember returned. Returns the notes dict (without bookkeeping)."""
    rep = with_away(rep)
    people = participants(rep)
    heard = heard_unmuted(rep)
    quoted = quoted_sources(rep)
    withheld: list[dict] = []
    recap = [str(x).strip() for x in raw.get("recap") or [] if str(x).strip()]
    why = screen("\n".join(recap), rep, quoted)
    if not recap:
        why.append("no recap lines")
    elif not 4 <= len(recap) <= 6:
        why.append(f"{len(recap)} lines instead of 4–6")
    for w in why:
        withheld.append({"field": "recap", "reason": w})
    decisions = []
    for i, d in enumerate(raw.get("decisions") or []):
        d = str(d).strip()
        if not d:
            continue
        why = screen(d, rep, quoted)
        if why:
            withheld += [{"field": f"decisions[{i}]", "reason": w} for w in why]
        else:
            decisions.append(d)
    items = []
    for i, it in enumerate(raw.get("action_items") or []):
        task = str((it or {}).get("task") or "").strip()
        if not task:
            continue
        due = (it or {}).get("due")
        due = str(due).strip() if due not in (None, "", "null") else None
        why = screen(f"{task}\n{due or ''}", rep, quoted)
        if why:
            withheld += [{"field": f"action_items[{i}]", "reason": w} for w in why]
            continue
        owner = match_owner(str((it or {}).get("owner") or ""), people)
        if due and not due_heard(due, rep, heard):
            withheld.append({"field": f"action_items[{i}].due", "reason": "due date not heard in the unmuted recording"})
            due = None
        items.append({"owner": owner, "task": task, "due": due})
    recap_ok = not any(w["field"] == "recap" for w in withheld)
    return {"recap": recap if recap_ok else [], "decisions": decisions, "action_items": items, "withheld": withheld,
            "check": {"passed": not withheld, "reasons": [f"{w['field']}: {w['reason']}" for w in withheld]}}


def write(ember: EmberClient, clean: Path, rep: dict, *, max_tokens: int = 1500) -> dict:
    """Gate (recap.ready), one Ember call on the clean copy, the code check. Returns notes + bookkeeping."""
    clean = Path(clean)
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    why = RC.ready(rep)
    if not why and clean.name != rep.get("clean_copy"):
        why = f"{clean.name} is not the clean copy of this report"
    if why:
        return {"recap": [], "decisions": [], "action_items": [], "withheld": [{"field": "notes", "reason": why}],
                "check": {"passed": False, "reasons": [f"notes: {why}"]}, "usd": 0.0, "source": clean.name, "at": at}
    people = participants(rep)
    prompt = PROMPT.replace("{participants}", ", ".join(people) if people else "names as shown")
    r = ember.chat([text(prompt), video(clean)], schema=SCHEMA, schema_name="hot_mic_notes", max_tokens=max_tokens,
                   temperature=0, tag=f"hotmic-notes {clean.name}", prompt_cache_key="hotmic-notes-v1")
    out = check(r.data or {}, rep)
    out.update({"usd": float(r.usd or 0.0), "call_id": r.call_id, "source": clean.name, "at": at,
                "by": "Muse Ember (from the clean copy)"})
    return out


CONTRACT = ("recap", "decisions", "action_items", "withheld", "check")


def as_json(notes: dict) -> dict:
    """notes.json: the contract fields only."""
    return {k: notes[k] for k in CONTRACT}


def as_recap(notes: dict) -> dict:
    """The same recap in the shape rep["recap"] had before (page: 'Recap attached' when it passed)."""
    reasons = [w["reason"] for w in notes["withheld"] if w["field"] in ("recap", "notes")]
    return {"attached": bool(notes["recap"]) and not reasons, "withheld": reasons, "lines": notes["recap"],
            "usd": notes.get("usd", 0.0), "call_id": notes.get("call_id"), "source": notes.get("source"),
            "at": notes.get("at"), "by": notes.get("by")}


def recipient_report(rep: dict, notes: dict) -> str:
    """recipient-report.txt with Decisions and Action items under the Recap (page.recipient_report stays as is)."""
    from .app import page as PG
    base = PG.recipient_report({**rep, "recap": as_recap(notes)})
    blocks = []
    if notes["decisions"]:
        blocks += ["Decisions:", ""] + [f"- {d}" for d in notes["decisions"]] + [""]
    if notes["action_items"]:
        blocks += ["Action items:", ""]
        for it in notes["action_items"]:
            blocks.append(f"- {it['owner']}: {it['task']}" + (f" (due {it['due']})" if it.get("due") else ""))
        blocks.append("")
    if not blocks:
        return base
    head = "This recording was checked by Hot Mic before it was sent."
    k = base.index(head)
    return base[:k] + "\n".join(blocks) + "\n" + base[k:]


def save(notes: dict, rep: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "notes.json").write_text(json.dumps(as_json(notes), indent=1, ensure_ascii=False))
    (out_dir / "recipient-report.txt").write_text(recipient_report(rep, notes))


def notes_folder(clean: Path, report: Path, ember: EmberClient, out: Path | None = None, echo=print) -> dict:
    """`python -m hotmic notes`. out = the report's folder (default): notes.json, recipient-report.txt, and the
    report itself gets rep["notes"] / rep["recap"] (report.html too, if there). Another out: the report is only read."""
    from .app import page as PG
    report = Path(report).resolve()
    rep = json.loads(report.read_text())
    notes = write(ember, Path(clean), rep)
    out = Path(out).resolve() if out else report.parent
    save(notes, rep, out)
    if out == report.parent:
        rep["notes"], rep["recap"] = as_json(notes), as_recap(notes)
        report.write_text(json.dumps(rep, indent=1, ensure_ascii=False))
        if (out / "report.html").exists():
            (out / "report.html").write_text(PG.render(rep, mode="report"))
    echo(json.dumps(as_json(notes), indent=1, ensure_ascii=False))
    echo(f"Ember ${notes.get('usd', 0.0):.5f} · {out / 'notes.json'}")
    return notes
