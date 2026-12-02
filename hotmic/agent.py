"""Agent entrance: a meeting's transcript and notes reach an agent only after Hot Mic checked it and re-checked the clean copy.

    python -m hotmic mcp --root <folder of check folders>                    # MCP server on stdio
    python -m hotmic agent <tool> --root <folder> [--meeting <id>]           # the same tools as JSON on stdout

Tools: list_meetings, get_check_status, get_transcript, get_notes, get_action_items.

The gate, for every content tool: `recap.ready(report)` must be None (a clean copy exists and its re-check is clean),
the file (`transcript.json` / `notes.json`) must exist, come from the clean copy and carry `check.passed == true`.
Otherwise the answer is {"status": "held" | "not_ready", "reason": ...} and not one line of content.
The text that passes the gate is screened once more with the rules of the recap (values of findings, Luhn,
password with a value, key formats); a hit holds the whole answer.

What never leaves, by construction: the output is built from a white list of fields. The rough text of the original
(`report["transcript"]`), the values of findings, the name of the source recording and the re-check log
(`mask_check.log[*].heard`) are never read by any tool.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .recap import finding_value_hits, key_hit, luhn_hit, password_hit, ready, screen

TOOLS = ("list_meetings", "get_check_status", "get_transcript", "get_notes", "get_action_items")
MEETING_TOOLS = TOOLS[1:]
GENERIC_REASON = "held by the code check (the reason is not shown)"
MOMENT_KINDS = {"spoken_password": "password spoken", "spoken_card": "card number spoken", "spoken_key": "key read aloud",
                "card_on_screen": "card on screen", "key_on_screen": "key on screen",
                "password_on_screen": "password on screen", "after_guest": "talk after the guest left",
                "away": "talk while the guest was away"}


# --- small safe readers -------------------------------------------------------------------------

def _load(path: Path):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _num(x):
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return None


def _str(x, limit: int = 4000) -> str:
    return x[:limit] if isinstance(x, str) else ("" if x is None else str(x)[:limit])


def _reason(r, rep: dict) -> str:
    """A reason is shown only if it is short, has no long number and no value of a finding / key / password."""
    r = _str(r, 300).strip()
    if not r or len(r) > 200 or re.search(r"\d{4,}", r):
        return GENERIC_REASON
    findings = rep.get("findings") or []
    if finding_value_hits(r, findings) or luhn_hit(r) or password_hit(r) or key_hit(r):
        return GENERIC_REASON
    return r


def _leaks(text: str, rep: dict) -> list[str]:
    return screen(text, rep)


# --- the folder of checks -----------------------------------------------------------------------

def _folder(root: Path, meeting) -> Path | None:
    """The check folder `meeting` names: a direct child of root with a report.json (no paths, no symlink out)."""
    if not isinstance(meeting, str) or not meeting or meeting in (".", "..") or "/" in meeting or "\\" in meeting:
        return None
    d = Path(root) / meeting
    try:
        if not d.is_dir() or d.resolve().parent != Path(root).resolve() or not (d / "report.json").is_file():
            return None
    except OSError:
        return None
    return d


def _report(d: Path) -> dict | None:
    rep = _load(d / "report.json")
    return rep if isinstance(rep, dict) else None


def _gate(rep: dict | None) -> str | None:
    """None = open. Else why the meeting is held (a fixed sentence of the code, never content)."""
    if rep is None:
        return "report.json is not readable"
    return ready(rep)


def _moment(kind: str, start: float, end: float, action: str) -> dict:
    t = int(start)
    return {"kind": kind, "start": start, "end": end, "action": action,
            "label": f"{MOMENT_KINDS.get(kind, 'other')}, {t // 60}:{t % 60:02d}"}


def _moments(rep: dict) -> list[dict]:
    """What Hot Mic held back: kind, time, action. Built from kinds and times only — no values, no text."""
    out = []
    for f in rep.get("findings") or []:
        if not f.get("confirmed"):
            continue
        k = f.get("kind") if f.get("kind") in MOMENT_KINDS else "other"
        a, b = _num(f.get("start")), _num(f.get("end"))
        if a is None or b is None:
            continue
        out.append(_moment(k, a, b, "muted" if k.startswith("spoken") else "blurred"))
    mask = rep.get("mask") or {}
    for w in mask.get("away") or []:
        try:
            a, b = _num(w[0]), _num(w[1])
        except (TypeError, IndexError, KeyError):
            continue
        if a is not None and b is not None:
            out.append(_moment("away", a, b, "muted"))
    cut = _num(mask.get("cut_at"))
    if cut is not None:
        out.append(_moment("after_guest", cut, _num(rep.get("duration")) or cut, "cut"))
    return sorted(out, key=lambda m: (m["start"], m["end"], m["kind"]))


# --- one content file behind the gate -----------------------------------------------------------

def _file(d: Path, rep: dict | None, name: str):
    """(data, None) when the meeting gate and the file's own check are open, else (None, {status, reason})."""
    why = _gate(rep)
    if why:
        return None, {"status": "held", "reason": why}
    data = _load(d / name)
    if data is None:
        return None, {"status": "not_ready", "reason": f"{name} has not been written yet"}
    if not isinstance(data, dict):
        return None, {"status": "not_ready", "reason": f"{name} is not readable"}
    if data.get("source", "clean") != "clean":
        return None, {"status": "held", "reason": f"{name} is not made from the clean copy"}
    chk = data.get("check")
    if not isinstance(chk, dict) or chk.get("passed") is not True:
        reasons = [_reason(r, rep) for r in (chk.get("reasons") if isinstance(chk, dict) else None) or []]
        return None, {"status": "held", "reason": "; ".join(dict.fromkeys(reasons)) or f"the check of {name} did not pass"}
    return data, None


def _withheld(items, rep: dict, key: str) -> list[dict]:
    out = []
    for w in items or []:
        if not isinstance(w, dict):
            continue
        row = {key: (_num(w.get(key)) if key != "field" else _str(w.get(key), 80))}
        if key == "start":
            row["end"] = _num(w.get("end"))
        row["reason"] = _reason(w.get("reason"), rep)
        out.append(row)
    return out


def _held_by_screen(texts: list[str], rep: dict, what: str) -> dict | None:
    hits = _leaks("\n".join(texts), rep) + [r for t in texts for r in _leaks(t, rep)]
    if hits:
        return {"status": "held", "reason": f"{what}: the second check on the way out found {len(set(hits))} rule(s) "
                f"firing (no content shown)"}
    return None


# --- the tools ----------------------------------------------------------------------------------

def list_meetings(root: Path) -> dict:
    out = []
    root = Path(root)
    for d in sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []:
        if _folder(root, d.name) is None:
            continue
        rep = _report(d)
        why = _gate(rep)
        row = {"id": d.name, "duration_s": _num((rep or {}).get("duration")),
               "checked_at": _str((rep or {}).get("checked_at"), 40) or None,
               "status": "held" if why else "open"}
        if why:
            row["reason"] = why
        out.append(row)
    return {"meetings": out}


def get_check_status(root: Path, meeting: str) -> dict:
    d = _folder(root, meeting)
    if d is None:
        return {"status": "not_found", "reason": "no such meeting"}
    rep = _report(d)
    why = _gate(rep)
    files = {}
    for key, name in (("transcript", "transcript.json"), ("notes", "notes.json")):
        data, err = _file(d, rep, name)
        files[key] = "available" if err is None else err["status"]
    out = {"meeting": meeting, "status": "held" if why else "open", "reason": why,
           "duration_s": _num((rep or {}).get("duration")), "checked_at": _str((rep or {}).get("checked_at"), 40) or None,
           "files": files, "held_moments": _moments(rep) if rep else []}
    return out


def get_transcript(root: Path, meeting: str) -> dict:
    d = _folder(root, meeting)
    if d is None:
        return {"status": "not_found", "reason": "no such meeting"}
    rep = _report(d)
    data, err = _file(d, rep, "transcript.json")
    if err:
        return {"meeting": meeting, **err}
    segs = []
    for s in data.get("segments") or []:
        if isinstance(s, dict) and isinstance(s.get("text"), str):
            segs.append({"start": _num(s.get("start")), "end": _num(s.get("end")),
                         "speaker": _str(s.get("speaker"), 80), "text": s["text"][:4000]})
    block = _held_by_screen([s["text"] for s in segs], rep, "transcript")
    if block:
        return {"meeting": meeting, **block}
    return {"meeting": meeting, "status": "open", "segments": segs,
            "withheld": _withheld(data.get("withheld"), rep, "start")}


def _notes_data(root: Path, meeting: str):
    d = _folder(root, meeting)
    if d is None:
        return None, None, {"status": "not_found", "reason": "no such meeting"}
    rep = _report(d)
    data, err = _file(d, rep, "notes.json")
    if err:
        return None, rep, {"meeting": meeting, **err}
    return data, rep, None


def _recap_texts(recap) -> list[str]:
    return [_str(x) for x in recap] if isinstance(recap, list) else ([_str(recap)] if recap else [])


def _items(data: dict) -> list[dict]:
    return [{"owner": _str(i.get("owner"), 120), "task": _str(i.get("task"), 1000), "due": _str(i.get("due"), 80)}
            for i in data.get("action_items") or [] if isinstance(i, dict)]


def get_notes(root: Path, meeting: str) -> dict:
    data, rep, err = _notes_data(root, meeting)
    if err:
        return err
    recap = data.get("recap")
    recap = [_str(x) for x in recap] if isinstance(recap, list) else _str(recap)
    decisions = [_str(x, 1000) for x in data.get("decisions") or []]
    block = _held_by_screen(_recap_texts(recap) + decisions, rep, "notes")
    if block:
        return {"meeting": meeting, **block}
    return {"meeting": meeting, "status": "open", "recap": recap, "decisions": decisions,
            "withheld": _withheld(data.get("withheld"), rep, "field")}


def get_action_items(root: Path, meeting: str) -> dict:
    data, rep, err = _notes_data(root, meeting)
    if err:
        return err
    items = _items(data)
    block = _held_by_screen([f"{i['owner']} {i['task']} {i['due']}" for i in items], rep, "action items")
    if block:
        return {"meeting": meeting, **block}
    return {"meeting": meeting, "status": "open", "action_items": items,
            "withheld": _withheld(data.get("withheld"), rep, "field")}


def call(tool: str, root: Path, meeting: str | None = None) -> dict:
    """One entrance for the CLI and the MCP server."""
    if tool == "list_meetings":
        return list_meetings(root)
    fn = {"get_check_status": get_check_status, "get_transcript": get_transcript, "get_notes": get_notes,
          "get_action_items": get_action_items}.get(tool)
    if fn is None:
        return {"status": "error", "reason": f"unknown tool (one of: {', '.join(TOOLS)})"}
    if not meeting:
        return {"status": "error", "reason": "meeting is required"}
    return fn(Path(root), meeting)


# --- MCP server (stdio) -------------------------------------------------------------------------

def build_server(root: Path):
    from mcp.server.fastmcp import FastMCP

    root = Path(root)
    mcp = FastMCP("hotmic")

    @mcp.tool()
    def list_meetings() -> dict:
        """List the checked meetings: id, duration, time of the check and whether the gate is open or held."""
        return call("list_meetings", root)

    @mcp.tool()
    def get_check_status(meeting: str) -> dict:
        """Gate state of one meeting (open, or held with the reason) and the moments Hot Mic held back: kind, time, action. No values."""
        return call("get_check_status", root, meeting)

    @mcp.tool()
    def get_transcript(meeting: str) -> dict:
        """The transcript of the clean copy, once Hot Mic checked it and re-checked the clean copy. Otherwise status held with a reason and no content."""
        return call("get_transcript", root, meeting)

    @mcp.tool()
    def get_notes(meeting: str) -> dict:
        """The recap and decisions of the clean copy, once the gate is open. Otherwise status held with a reason and no content."""
        return call("get_notes", root, meeting)

    @mcp.tool()
    def get_action_items(meeting: str) -> dict:
        """Action items (owner, task, due) of the clean copy, once the gate is open. Otherwise status held with a reason and no content."""
        return call("get_action_items", root, meeting)

    return mcp


def serve(root: Path) -> None:
    build_server(root).run(transport="stdio")
