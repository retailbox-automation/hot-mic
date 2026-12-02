"""The Hot Mic screen: one page built from a check result (report.json).

Layout (top to bottom): the held email with the recording → one card per moment that should not leave
(time, what, the evidence with the secret hidden, before → after frames of the real recording, the action
taken) → what Ember found when it re-watched and re-listened to the clean copy → Send clean version.
Everything is escaped; the page has no external requests.
"""
from __future__ import annotations

import html
import json
import re

from ..recap import attached as recap_lines
from ..recap import finding_value_hits, key_hit, luhn_hit, password_hit, ready, withheld_line
from ..verify import SCREEN, SPOKEN

TITLES = {"spoken_password": "Password spoken", "spoken_card": "Card number spoken", "spoken_key": "Key read aloud",
          "card_on_screen": "Card number on screen", "key_on_screen": "Key on screen",
          "password_on_screen": "Password on screen", "after_guest": "Talk after guest left",
          "away": "Talk while the guest was away"}
ACTIONS = {"spoken": "Mute audio", "screen": "Blur area", "after_guest": "Cut tail", "away": "Mute audio"}
DONE = {"spoken": "Muted", "screen": "Blurred", "after_guest": "Cut", "away": "Muted"}


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def mmss(t: float | None) -> str:
    if t is None:
        return "–"
    t = max(0, int(round(float(t))))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def length(t: float) -> str:
    t = int(round(float(t)))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def span_words(seconds: float) -> str:
    s = int(round(seconds))
    if s < 90:
        return f"{s} seconds"
    return f"{round(s / 60)} minutes"


def applied_mute(rep: dict, ci: list[int]) -> tuple[float, float] | None:
    """The mute that is really in the clean copy for this spoken finding (after margins, shifts and widening),
    clipped to the cut."""
    conf = [f for f in rep.get("findings", []) if f.get("confirmed")]
    m = rep.get("mask") or {}
    cut = m.get("cut_at")
    for i in ci:
        if i >= len(conf):
            continue
        a, b = conf[i]["start"], conf[i]["end"]
        for x, y in m.get("mute") or []:
            if x < b and y > a:
                return x, (min(y, cut) if cut is not None else y)
    return None


def moments(rep: dict) -> list[dict]:
    """Confirmed findings (indexed in the order of confirmed findings, as the mask plan does) grouped into what
    the person sees: screen findings of the same kind that overlap in
    time are one moment (a key id and its secret on one screen); the after-guest tail is the last one."""
    conf = [(ci, f) for ci, f in enumerate(f for f in rep.get("findings", []) if f.get("confirmed"))]
    cut = (rep.get("mask") or {}).get("cut_at")
    out: list[dict] = []
    for i, f in conf:
        kind = f["kind"]
        mod = "spoken" if kind in SPOKEN else "screen"
        prev = out[-1] if out else None
        if prev and mod == "screen" and prev["kind"] == kind and f["start"] <= prev["end"] + 0.5:
            prev["end"], prev["ci"] = max(prev["end"], f["end"]), prev["ci"] + [i]
            continue
        sub = "value hidden"   # the type is the title, the time is on the chip: nothing of the value
        action_done = ACTIONS[mod]
        inside_cut = cut is not None and f["start"] >= cut
        out.append({"kind": kind, "mod": mod, "start": f["start"], "end": f["end"], "title": TITLES.get(kind, kind),
                    "sub": sub, "action": action_done, "done": DONE[mod], "ci": [i],
                    "note": "inside the cut tail" if inside_cut else ""})
    for a, b in (rep.get("mask") or {}).get("away") or []:   # a mask action from the participant timeline, not a finding
        out.append({"kind": "away", "mod": "away", "start": float(a), "end": float(b), "title": TITLES["away"],
                    "sub": "hosts only: the guest had dropped and came back", "action": ACTIONS["away"],
                    "done": DONE["away"], "ci": [], "note": ""})
    out.sort(key=lambda m: m["start"])
    ex = rep.get("exit") or {}
    if cut is not None:
        tail = float(rep["duration"]) - float(cut)
        out.append({"kind": "after_guest", "mod": "after_guest", "start": float(cut), "end": float(rep["duration"]),
                    "title": TITLES["after_guest"], "sub": f"{span_words(tail)} of internal talk",
                    "action": ACTIONS["after_guest"], "done": DONE["after_guest"], "ci": [],
                    "note": ex.get("reason", "")})
    return out


def recheck(rep: dict) -> dict:
    """What Ember found when it re-watched and re-listened to the clean copy, round by round."""
    mc = rep.get("mask_check")
    if not mc:
        return {"ran": False}
    conf = [f for f in rep.get("findings", []) if f.get("confirmed")]
    rounds, usd, n, prev = [], 0.0, 0, {}
    for e in mc.get("log", []):
        lines = []
        for h in e.get("heard", []):
            a, b = h["span"]
            usd, n = usd + h.get("usd", 0), n + 1
            lines.append({"how": "heard", "at": f"{mmss(a)}–{mmss(b)}",   # the status only, never the words that were heard
                          "text": f"re-listened {mmss(a)}–{mmss(b)}: "
                                  + ("a secret still audible" if h.get("values") else "no secret audible")})
        for s in e.get("seen", []):
            usd, n = usd + s.get("usd", 0), n + 1
            lines.append({"how": "seen", "at": mmss(s["t"]),
                          "text": f"re-watched the frame at {mmss(s['t'])}: "
                                  + ("nothing readable" if not s.get("readable") else
                                     f"{len(s['readable'])} value(s) still readable")})
        leaks = []
        for lk in e.get("leaks", []):
            f = conf[lk["finding"]] if lk["finding"] < len(conf) else {}
            what = TITLES.get(f.get("kind", ""), "a secret").lower()
            if lk["how"] == "heard":
                k = str(lk["finding"])
                w = (e.get("widen_s") or {}).get(k) or 0.0
                step = w - prev.get(k, 0.0)
                leaks.append(f"part of the {what.replace(' spoken', '')} was still audible → mute widened"
                             + (f" by {step:g} s on each side" if step else "")
                             + (f" ({w:g} s in total)" if step and w != step else ""))
            else:
                leaks.append(f"part of the {what.replace(' on screen', '')} was still readable → blur area enlarged")
        prev = dict(e.get("widen_s") or {})
        rounds.append({"round": e["round"] + 1, "lines": lines, "leaks": leaks})
    return {"ran": True, "rounds": rounds, "clean": bool(mc.get("clean_of_secrets")), "widened": any(r["leaks"] for r in rounds),
            "usd": usd, "calls": n}


# ---- transcript.json / notes.json: shown only through the gate ------------------------------------------
# Never output here: report["transcript"] (rough text of the ORIGINAL), the values of findings,
# mask_check.log[*].heard, the text of withheld parts (only their time span and a reason).
NOTES_TITLE = "Notes (written by Muse Ember from the clean copy)"
SHOWN_ROWS = 6   # a longer transcript is folded to this many rows, with "show all"
MUTE_HINT = re.compile(r"(?i)mut|away|\bcut\b|tail|silen")


def clock(t: float | None) -> str:
    if t is None:
        return "–"
    t = max(0, int(float(t)))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def _leaky(text: str, rep: dict) -> bool:
    """The same value rules as the recap (finding values, Luhn, password word + value, key format): belt and braces
    on top of the check the file already passed."""
    t = str(text or "")
    return bool(finding_value_hits(t, rep.get("findings") or []) or luhn_hit(t) or password_hit(t) or key_hit(t))


def _clean_reason(text, rep: dict) -> str:
    s = " ".join(str(text or "").split())
    return "the check did not pass" if (not s or _leaky(s, rep)) else s


def doc_gate(rep: dict, doc) -> tuple[str, str]:
    """("none", "") no file · ("held", why) file exists but must not be shown · ("ok", "") may be shown and attached.
    Open only when the clean copy exists and was re-checked clean (recap.ready) AND the file's own check passed."""
    if doc is None:
        return "none", ""
    why = ready(rep)
    if why:
        return "held", why
    ck = doc.get("check") if isinstance(doc, dict) else None
    if not isinstance(ck, dict) or ck.get("passed") is not True:
        reasons = ck.get("reasons") if isinstance(ck, dict) and isinstance(ck.get("reasons"), list) else []
        return "held", "; ".join(_clean_reason(x, rep) for x in reasons) or "the check did not pass"
    return "ok", ""


def gates(rep: dict, extras) -> dict[str, tuple[str, str]]:
    ex = extras or {}
    return {k: doc_gate(rep, ex.get(k)) for k in ("transcript", "notes")}


def attached_docs(rep: dict, extras) -> list[str]:
    """'Transcript attached' / 'Notes attached' — only for files that are present and passed the gate."""
    g = gates(rep, extras)
    return [f"{label} attached" for key, label in (("notes", "Notes"), ("transcript", "Transcript"))
            if g[key][0] == "ok"]


def has_notes(extras) -> bool:
    """A notes.json exists (shown or held): it takes the place of the recap block and of the 'Recap attached' line."""
    return (extras or {}).get("notes") is not None


def attachment_lines(rep: dict, extras) -> list[str]:
    docs = attached_docs(rep, extras)
    if "Notes attached" in docs:
        first = []
    elif has_notes(extras):
        first = ["Report attached"]
    else:
        first = [attachment_label(rep)]
    return first + docs


def _muted_spans(rep: dict) -> list[tuple[float, float]]:
    m = rep.get("mask") or {}
    spans = [(float(a), float(b)) for a, b in (m.get("away") or []) + (m.get("mute") or [])]
    if m.get("cut_at") is not None:
        spans.append((float(m["cut_at"]), float("inf")))
    return spans


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def transcript_rows(rep: dict, doc: dict) -> list[dict]:
    """Rows in time order: {"t", "held": bool, "when", "who", "text"}. A withheld part has a time span and a reason, no text."""
    rows = []
    for s in doc.get("segments") or []:
        a = _num((s or {}).get("start"))
        if a is None:
            continue
        text = " ".join(str(s.get("text") or "").split())
        if _leaky(text, rep):
            rows.append({"t": a, "held": True, "when": clock(a), "who": "", "text": "held: contains a value that must not leave"})
        elif text:
            rows.append({"t": a, "held": False, "when": clock(a), "who": str(s.get("speaker") or "").strip(), "text": text})
    spans = _muted_spans(rep)
    for w in doc.get("withheld") or []:
        a, b = _num((w or {}).get("start")), _num((w or {}).get("end"))
        if a is None:
            continue
        reason = _clean_reason(w.get("reason"), rep)
        if re.match(r"(?i)\s*(muted|held)\s*:", reason):
            label = reason
        else:
            muted = bool(MUTE_HINT.search(reason)) or (b is not None and any(x < b and y > a for x, y in spans))
            label = ("muted: " if muted else "held: ") + reason
        when = clock(a) + (f"–{clock(b)}" if b is not None else "")
        rows.append({"t": a, "held": True, "when": when, "who": "", "text": label})
    rows.sort(key=lambda r: r["t"])
    return rows


def transcript_html(rep: dict, doc, gate: tuple[str, str]) -> str:
    state, why = gate
    if state == "none":
        return ""
    head = '<h2>Transcript <small>from the clean copy</small></h2>'
    if state == "held":
        return f'<section class="doc held" id="transcript">{head}<p class="heldline">held: {esc(why)}</p></section>'
    rows = []
    for r in transcript_rows(rep, doc):
        if r["held"]:
            rows.append(f'<p class="seg held"><b class="ts">{esc(r["when"])}</b><span class="hl">{esc(r["text"])}</span></p>')
        else:
            who = f'<b class="who">{esc(r["who"])}</b> · ' if r["who"] else ""
            rows.append(f'<p class="seg"><b class="ts">{esc(r["when"])}</b><span>{who}{esc(r["text"])}</span></p>')
    if not rows:
        return f'<section class="doc" id="transcript">{head}<p class="heldline">No speech.</p></section>'
    if len(rows) <= SHOWN_ROWS:
        return f'<section class="doc" id="transcript">{head}<div class="rows">{"".join(rows)}</div></section>'
    # folded without script (works from file:// and in the static export): a checkbox shows the rest
    return (f'<section class="doc" id="transcript">{head}<input type="checkbox" id="tshow" class="tshow" aria-label="show all rows">'
            f'<div class="rows folded">{"".join(rows)}</div>'
            f'<label for="tshow" class="more"><span class="all">Show all {len(rows)} rows</span>'
            f'<span class="less">Show fewer</span></label></section>')


def notes_html(rep: dict, doc, gate: tuple[str, str]) -> str:
    state, why = gate
    if state == "none":
        return ""
    head = f'<h2>{esc(NOTES_TITLE)}</h2>'
    if state == "held":
        return f'<section class="doc held" id="notes">{head}<p class="heldline">held: {esc(why)}</p></section>'

    def safe(x) -> str:
        t = " ".join(str(x or "").split())
        return "held: contains a value that must not leave" if _leaky(t, rep) else t

    parts = []
    raw = doc.get("recap")   # the contract says a string; a list of short lines is shown as a list
    if isinstance(raw, list):
        lines = [safe(x) for x in raw if str(x or "").strip()]
        if lines:
            parts.append("<h3>Recap</h3><ul>" + "".join(f"<li>{esc(x)}</li>" for x in lines) + "</ul>")
    elif safe(raw):
        parts.append(f'<h3>Recap</h3><p class="nrecap">{esc(safe(raw))}</p>')
    decisions = [safe(x) for x in doc.get("decisions") or [] if str(x or "").strip()]
    parts.append("<h3>Decisions</h3>" + ("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in decisions) + "</ul>"
                                         if decisions else '<p class="none">None recorded.</p>'))
    items = []
    for it in doc.get("action_items") or []:
        it = it if isinstance(it, dict) else {}
        cells = [safe(it.get("owner")) or "unassigned", safe(it.get("task"))]
        if it.get("due"):
            cells.append("due " + safe(it["due"]))
        items.append("<li>" + " · ".join(esc(c) for c in cells if c) + "</li>")
    parts.append("<h3>Action items</h3>" + ("<ul>" + "".join(items) + "</ul>" if items else '<p class="none">None recorded.</p>'))
    for w in doc.get("withheld") or []:
        w = w if isinstance(w, dict) else {}
        field = " ".join(str(w.get("field") or "a field").split())
        parts.append(f'<p class="heldline">held: {esc(_clean_reason(field, rep))} — {esc(_clean_reason(w.get("reason"), rep))}</p>')
    return f'<section class="doc" id="notes">{head}{"".join(parts)}</section>'


RECAP_TITLE = "Recap (written by Muse Ember from the clean copy)"


def attachment_label(rep: dict) -> str:
    """What the held email carries next to the recording: a recap only when one was written and passed the check."""
    return "Recap attached" if recap_lines(rep) else "Report attached"


def recipient_report(rep: dict, extras=None) -> str:
    """The short note that goes to the recipient with the clean copy (plain text); the recap, if attached, on top.
    extras: {"transcript": dict|None, "notes": dict|None} — listed as attached only when they pass the gate."""
    ms = moments(rep)
    lines = []
    rl = [] if has_notes(extras) else recap_lines(rep)
    if rl:
        lines += [RECAP_TITLE + ":", ""] + [f"- {x}" for x in rl] + [""]
    lines += ["This recording was checked by Hot Mic before it was sent.", ""]
    if attached_docs(rep, extras):
        lines += attached_docs(rep, extras) + [""]
    if not ms:
        lines.append("Nothing had to be removed.")
    for m in ms:
        if m["mod"] == "after_guest":
            lines.append(f"- Cut the last {span_words(m['end'] - m['start'])} (internal talk after the guest left, from {mmss(m['start'])}).")
        elif m["note"]:
            continue
        else:
            what = m["title"].lower()
            lines.append(f"- {m['done']} {mmss(m['start'])}–{mmss(m['end'])}: {what}.")
    rc = recheck(rep)
    if rc["ran"]:
        lines += ["", "The clean copy was re-checked by watching and listening to it again: "
                  + ("nothing sensitive was readable or audible." if rc["clean"] else "something may still be audible.")]
    return "\n".join(lines) + "\n"


CSS = """
:root{--bg:#fbf7f4;--ink:#1b1414;--muted:#6b6262;--red:#c8202a;--pink:#fde3e3;--line:#eadfdb;--card:#fffdfb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.35 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Helvetica,Arial,sans-serif}
.wrap{max-width:1560px;margin:0 auto;padding:18px 22px 28px;position:relative}
.brand{position:absolute;left:36px;top:10px;font-size:40px;font-weight:800;letter-spacing:-.5px}
.tabs{display:flex;justify-content:center;gap:10px;margin:0 0 4px}
.tabs a{font-size:17px;font-weight:600;color:var(--muted);text-decoration:none;padding:6px 18px;border:2px solid var(--line);border-radius:999px;background:var(--card)}
.tabs a.on{color:#fff;background:var(--ink);border-color:var(--ink)}
.tabnote{text-align:center;color:var(--muted);font-size:15px;margin:0 0 2px}
header{text-align:center}
.meta{font-size:30px;font-weight:500;margin-top:2px}
h1{font-size:56px;line-height:1.1;margin:8px 0 6px;font-weight:800;letter-spacing:-.5px}
.pill{display:inline-block;background:var(--pink);color:var(--red);font-weight:600;font-size:31px;padding:2px 24px;border-radius:12px}
.pill.ok{background:#e3f4e8;color:#17793b}
.mail{position:relative;margin:14px 44px 0;background:var(--card);border:2px solid var(--line);border-radius:18px;padding:18px 30px 20px 30px;display:grid;grid-template-columns:110px 1fr;column-gap:20px}
.env{width:62px;height:44px;margin-top:10px}
.hdr{font-size:27px;line-height:1.45}.hdr b{font-weight:700}
.rule{grid-column:2;border-top:2px solid var(--line);margin:12px 0 18px}
.att{grid-column:2;display:flex;align-items:center;gap:36px}
.thumb{position:relative;width:368px;height:176px;border:3px solid #1b1414;border-radius:10px;overflow:hidden;background:#222}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.dur{position:absolute;left:6px;bottom:6px;background:rgba(20,20,20,.85);color:#fff;font-size:19px;padding:2px 10px 2px 8px;border-radius:6px}
.dur:before{content:"▶";margin-right:8px;font-size:15px}
.attname{font-size:20px;color:var(--muted);line-height:1.6}.attname b{color:var(--ink);font-weight:600}
.stamp{position:absolute;right:36px;top:128px;transform:rotate(-7deg);border:7px solid var(--red);background:var(--pink);color:var(--red);font-size:52px;font-weight:800;padding:4px 26px;border-radius:16px;letter-spacing:-.5px}
.stamp.ok{border-color:#17793b;background:#e3f4e8;color:#17793b}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:16px;margin:26px 0 0}
.card{background:var(--card);border:2px solid var(--line);border-radius:18px;padding:18px 18px 16px;display:grid;grid-template-rows:auto 1fr auto auto}
.top{display:flex;gap:18px;align-items:flex-start}
.cards.many{grid-template-columns:repeat(auto-fit,minmax(255px,1fr))}.cards.many .ttl{font-size:20px}.cards.many .tc{font-size:18px}.cards.many .sub{font-size:15px}
.cards.many .card{padding:14px 12px 12px}.cards.many .btn{font-size:18px;padding:3px 10px}@media (min-width:1100px){.cards.many .lbl{display:none}.cards.many .act{justify-content:space-between}}.cards.many .chk{width:32px;height:32px}.cards.many .chk svg{width:20px;height:20px}
.cards.dense .top{gap:12px}.cards.dense .ttl{font-size:23px}.cards.dense .sub{font-size:17px}.cards.dense .tc{font-size:21px;padding:2px 10px}
.cards.dense .card{padding:16px 14px 14px}.cards.dense .btn{width:auto;padding:4px 16px;font-size:21px}
.tc{background:var(--pink);color:var(--red);font-weight:600;font-size:24px;padding:3px 13px;border-radius:9px;font-variant-numeric:tabular-nums}
.ttl{font-size:27px;font-weight:700;line-height:1.1}
.sub{font-size:20px;color:var(--muted);margin-top:6px}
.ba{display:grid;grid-template-columns:1fr 30px 1fr;align-items:end;margin:18px 0 20px;align-self:end}
.arrow{text-align:center;font-size:30px;color:#4a4040}
.fr{position:relative;border-radius:8px;overflow:hidden;aspect-ratio:16/10;background:#ece4f3}
.fr img{width:100%;height:100%;object-fit:cover;display:block}
.fr.after img{filter:saturate(.85)}
.ovl{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(40,36,48,.45)}
.ovl svg{width:64px;height:64px}
.cutline{position:absolute;top:0;bottom:0;right:16%;border-right:3px dashed #fff}
.cutlbl{position:absolute;left:8px;bottom:6px;color:#fff;font-size:15px;background:rgba(20,20,20,.6);padding:1px 7px;border-radius:5px}
.act{display:flex;align-items:center;gap:16px}
.chk{width:40px;height:40px;border-radius:7px;background:var(--red);display:flex;align-items:center;justify-content:center;flex:none;border:0;cursor:pointer}
.chk svg{width:26px;height:26px}
.chk.off{background:#fff;border:3px solid var(--red)}.chk.off svg{display:none}
.applied{margin-top:8px;font-size:14px;color:var(--muted)}
.lbl{flex:1;min-width:0;font-size:15px;line-height:1.2;color:var(--muted);overflow-wrap:anywhere}
.btn{border:3px solid var(--red);color:var(--red);background:#fff;font-weight:600;font-size:25px;border-radius:12px;padding:4px 0;width:212px;text-align:center;cursor:pointer;font-family:inherit}
.btn.on{background:var(--pink)}
.recheck{margin:22px 0 0;background:var(--card);border:2px solid var(--line);border-left:8px solid #17793b;border-radius:18px;padding:16px 24px}
.recheck.warn{border-left-color:var(--red)}
.recheck h2{margin:0 0 6px;font-size:23px;line-height:1.2}
.recheck{display:grid;grid-template-columns:400px 1fr;column-gap:26px;align-items:start}
.recheck .rounds{font-size:17px;color:#3d3535}
.recheck .rnd{margin:2px 0 4px}.recheck .rnd b{color:var(--ink)}.recheck .leak{color:var(--red);font-weight:600}
.recheck .fin{margin-top:6px;font-size:19px;font-weight:600}
.recheck .fin.ok{color:#17793b}
footer{display:grid;grid-template-columns:1fr auto auto 1fr;align-items:center;gap:48px;margin-top:24px}
footer .send{grid-column:2}
.send{background:var(--red);color:#fff;border:0;border-radius:14px;font-size:38px;font-weight:600;padding:12px 62px;cursor:pointer;font-family:inherit}
.send:disabled{opacity:.5;cursor:default}
.play{font-size:30px;color:#3d3535;text-decoration:underline;background:none;border:0;cursor:pointer;font-family:inherit}
.play:disabled{color:#aaa;cursor:default}
.sample{justify-self:end;align-self:end;color:var(--muted);font-size:15px;text-align:right;line-height:1.5;white-space:nowrap}
.sample b{font-weight:400;font-size:20px}
.sent{margin:26px 44px 0;background:var(--card);border:2px solid var(--line);border-radius:18px;padding:22px 30px}
.sent pre{white-space:pre-wrap;font:18px/1.5 inherit;font-family:inherit;margin:8px 0 0;color:#3d3535}
.sent .path{font-size:16px;color:var(--muted);margin-top:10px}
.recap{margin:18px 44px 0;background:var(--card);border:2px solid var(--line);border-left:8px solid #17793b;border-radius:18px;padding:14px 28px}
.recap h2{margin:0 0 6px;font-size:23px}.recap ul{margin:0;padding-left:22px;font-size:19px;line-height:1.5;color:#3d3535}
.recap.withheld{border-left-color:var(--red);color:var(--muted);font-size:17px}
h2.sec{margin:26px 4px 0;font-size:26px}
.doc{margin:18px 44px 0}
.tshow{position:absolute;opacity:0;pointer-events:none}
.rows.folded .seg:nth-child(n+7){display:none}.tshow:checked~.rows.folded .seg{display:grid}
.more{display:inline-block;margin-top:8px;font-size:17px;font-weight:600;color:var(--red);cursor:pointer;text-decoration:underline}
.more .less,.tshow:checked~.more .all{display:none}.tshow:checked~.more .less{display:inline}
.tshow:focus-visible~.more{outline:3px solid var(--red);outline-offset:3px}
.doc{background:var(--card);border:2px solid var(--line);border-left:8px solid #17793b;border-radius:18px;padding:16px 24px 14px;min-width:0}
.doc.held{border-left-color:var(--red)}
.doc h2{margin:0 0 8px;font-size:24px;line-height:1.2}.doc h2 small{font-size:15px;font-weight:400;color:var(--muted);margin-left:8px}
.doc h3{margin:14px 0 4px;font-size:16px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.doc p,.doc li{font-size:18px;line-height:1.45;color:#3d3535;overflow-wrap:anywhere}
.doc ul{margin:0;padding-left:22px}.doc p{margin:0}
.seg{display:grid;grid-template-columns:118px 1fr;column-gap:10px;padding:3px 0}.seg .ts{font-variant-numeric:tabular-nums;color:var(--red);white-space:nowrap}
.seg .who{color:var(--ink)}
.seg.held{color:var(--muted)}.seg.held .hl{font-style:italic}
.heldline{color:var(--red)!important;font-size:17px!important;margin:6px 0 0!important}
.none{color:var(--muted)!important}
.sendwrap{grid-column:2;text-align:center}.sendnote{margin-top:8px;color:var(--muted);font-size:15px}
@media (max-width:760px){
.wrap{padding:12px 12px 22px}.brand{position:static;font-size:30px;text-align:center}
.tabs{flex-wrap:wrap}.tabs a{font-size:15px;padding:5px 12px}
.meta{font-size:18px}h1{font-size:30px}.pill{font-size:18px;padding:2px 14px}
.mail{margin:12px 0 0;padding:14px 14px 16px;grid-template-columns:1fr;row-gap:6px}
.env{width:36px;height:26px;margin:0}.hdr{font-size:16px;overflow-wrap:anywhere}.rule,.att{grid-column:1}.rule{margin:6px 0 12px}
.att{flex-direction:column;align-items:flex-start;gap:10px}.thumb{width:100%;max-width:368px;height:auto;aspect-ratio:368/176}
.attname{font-size:16px}.stamp{position:static;display:inline-block;transform:rotate(-3deg);font-size:24px;border-width:4px;padding:2px 14px;margin-top:10px}
.recap{margin:14px 0 0;padding:12px 16px}.recap ul{font-size:16px}
.cards{grid-template-columns:1fr}.recheck{grid-template-columns:1fr;row-gap:8px}
.doc{margin:14px 0 0;padding:14px 16px}.doc p,.doc li{font-size:16px}
.seg{grid-template-columns:96px 1fr;column-gap:6px}
.sent{margin:18px 0 0;padding:16px}
footer{grid-template-columns:1fr;gap:14px;justify-items:center}footer .send,.sendwrap{grid-column:1}
.send{font-size:24px;padding:10px 28px}.play{font-size:20px}.sample{justify-self:center;text-align:center;white-space:normal}
}
dialog{border:0;border-radius:16px;padding:0;background:#111}dialog video{display:block;max-width:86vw;max-height:80vh}
dialog form{position:absolute;right:8px;top:6px}dialog button{font-size:22px;background:#fff;border:0;border-radius:8px;cursor:pointer}
"""

ENVELOPE = ('<svg class="env" viewBox="0 0 62 44" fill="none" stroke="#c8202a" stroke-width="5" stroke-linejoin="round">'
            '<rect x="3" y="3" width="56" height="38" rx="6"/><path d="M5 7l26 19 26-19"/></svg>')
TICK = '<svg viewBox="0 0 26 26" fill="none" stroke="#fff" stroke-width="4"><path d="M5 13.5l5.5 5.5L21 7.5"/></svg>'
MUTE = ('<svg viewBox="0 0 64 64" fill="#fff"><path d="M8 24h11l15-12v40L19 40H8z"/>'
        '<path d="M42 24l14 16M56 24L42 40" stroke="#fff" stroke-width="5" stroke-linecap="round"/></svg>')
SCISSORS = ('<svg viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round">'
            '<circle cx="16" cy="46" r="8"/><circle cx="48" cy="46" r="8"/><path d="M21 40L46 10M43 40L18 10"/></svg>')


def _frame(src: str | None, cls: str, overlay: str = "", label: str = "") -> str:
    img = f'<img src="{esc(src)}" alt="">' if src else ""
    return f'<div class="fr {cls}">{img}{overlay}{f"<span class=cutlbl>{esc(label)}</span>" if label else ""}</div>'


def _card(m: dict, fr: dict, k: int) -> str:
    before, after = fr.get("before"), fr.get("after")
    if m["mod"] in ("spoken", "away"):
        after_html = _frame(after or before, "after", f'<div class="ovl">{MUTE}</div>',
                            "cut with the tail" if m["note"] else "")
    elif m["mod"] == "after_guest":
        after_html = _frame(after, "after", f'<div class="ovl">{SCISSORS}</div><div class="cutline"></div>',
                            f"ends at {mmss(m['start'])}")
    else:
        after_html = _frame(after, "after")
    label = {"spoken": f"{mmss(m['start'])}–{mmss(m['end'])}",
             "screen": f"{mmss(m['start'])}–{mmss(m['end'])}",
             "away": f"{mmss(m['start'])}–{mmss(m['end'])}",
             "after_guest": f"after {mmss(m['start'])}"}[m["mod"]]
    if m["note"] and m["mod"] != "after_guest":
        label += " · " + m["note"]
    applied = ""
    if m["mod"] == "spoken" and m.get("applied"):
        x, y = m["applied"]
        applied = (f'<div class="applied">muted in the clean copy: {mmss(x)}–{mmss(y)}'
                   f'{" (then the tail is cut)" if m.get("cut_after") else ""}</div>')
    return (f'<section class="card" data-k="{k}"><div class="top"><span class="tc">{mmss(m["start"])}</span><div>'
            f'<div class="ttl">{esc(m["title"])}</div><div class="sub">{esc(m["sub"])}</div></div></div>'
            f'<div class="ba">{_frame(before, "before")}<div class="arrow">→</div>{after_html}</div>'
            f'<div class="act"><button class="chk" aria-label="included in the clean copy" title="Included in the clean copy">{TICK}</button>'
            f'<span class="lbl">{esc(label)}</span>'
            f'<button class="btn on" data-k="{k}">{esc(m["action"])}</button></div>{applied}</section>')


def tabs_html(tabs) -> str:
    """tabs: [{"label", "href", "on", "note"}] — links between replayed runs (static pages, no script)."""
    if not tabs:
        return ""
    links = "".join(f'<a href="{esc(t["href"])}"{" class=on" if t.get("on") else ""}>{esc(t["label"])}</a>' for t in tabs)
    note = next((t.get("note") for t in tabs if t.get("on") and t.get("note")), "")
    return f'<nav class="tabs">{links}</nav>' + (f'<div class="tabnote">{esc(note)}</div>' if note else "")


def render(rep: dict, *, mode: str = "server", sent_path: str = "", tabs=None, extras=None) -> str:
    """mode: "server" — `hotmic serve` (Send writes to the local outbox through POST /send);
    "static" — a file that works from file:// or any static host (Send shows the sent screen, nothing leaves);
    "report" — report.html next to a check result (no buttons that need a server).
    extras: {"transcript": dict|None, "notes": dict|None} — transcript.json / notes.json of the check folder."""
    app = rep.get("app") or {}
    frames = app.get("frames") or {}
    ms = moments(rep)
    n = len(ms)
    rc = recheck(rep)
    held = rep.get("verdict") == "hold"
    title = app.get("title") or rep.get("source", "Recording")
    meta = " · ".join(x for x in (title, app.get("date"), length(rep.get("duration", 0))) if x)
    plural = "s" if n != 1 else ""
    if held:
        head = f'<h1>{n} moment{plural} should not leave</h1><span class="pill">Held — not sent yet</span>'
    else:
        head = '<h1>Nothing should stop this recording</h1><span class="pill ok">Clear to send</span>'
    sent_head = '<h1>Sent: clean version + report</h1><span class="pill ok">Clean copy delivered — the original stays here</span>'
    att = app.get("original_name") or rep.get("source", "")
    thumb = f'<img src="{esc(frames["thumb"])}" alt="">' if frames.get("thumb") else ""
    stamp = (f'<div class="stamp">Held — {n} moment{plural}</div>' if held else '<div class="stamp ok">Clear</div>')
    mail = (f'<div class="mail">{ENVELOPE}<div class="hdr"><b>To:</b> {esc(app.get("to", "client@example.com"))}<br>'
            f'<b>Subject:</b> {esc(app.get("subject", "Recap and recording from today"))}</div><div class="rule"></div>'
            f'<div class="att"><div class="thumb">{thumb}<span class="dur">{length(rep.get("duration", 0))}</span></div>'
            f'<div class="attname"><b id="attname">{esc(att)}</b><br>'
            + "<br>".join(esc(x) for x in attachment_lines(rep, extras)) + '</div></div>'
            f'<span id="stamp">{stamp}</span></div>')
    body = [f'<div class="brand">Hot Mic</div>{tabs_html(tabs)}<header><div class="meta">{esc(meta)}</div>'
            f'<div id="head">{head}</div></header>', mail]
    g = gates(rep, extras)
    ex = extras or {}
    notes_block = notes_html(rep, ex.get("notes"), g["notes"])
    transcript_block = transcript_html(rep, ex.get("transcript"), g["transcript"])
    rl = recap_lines(rep)
    if notes_block:   # one block instead of the recap: Notes (Recap / Decisions / Action items)
        body.append(notes_block)
    elif rl:
        body.append(f'<section class="recap"><h2>{esc(RECAP_TITLE)}</h2><ul>'
                    + "".join(f"<li>{esc(x)}</li>" for x in rl) + "</ul></section>")
    elif withheld_line(rep):
        body.append(f'<section class="recap withheld"><div>{esc(withheld_line(rep))}</div></section>')
    fm = frames.get("moments") or []
    cut = (rep.get("mask") or {}).get("cut_at")
    for m in ms:
        if m["mod"] == "spoken" and rep.get("mask_check"):
            m["applied"] = applied_mute(rep, m["ci"])
            if m["applied"] and cut is not None:
                m["cut_after"] = any(y > cut for x, y in (rep["mask"].get("mute") or []) if (x, min(y, cut)) == m["applied"])
    if transcript_block:
        body.append(transcript_block)
    review = ['<h2 class="sec">Held moments</h2>' if (notes_block or transcript_block) and n else ""]
    review += [f'<div class="cards{" dense" if n >= 4 else ""}{" many" if n >= 5 else ""}">' + "".join(_card(m, fm[k] if k < len(fm) else {}, k) for k, m in enumerate(ms))
              + "</div>"]
    if rc["ran"]:
        rows = []
        for r in rc["rounds"]:
            parts = [esc(x["text"]) for x in r["lines"]]
            parts += [f'<span class="leak">{esc(x)}</span>' for x in r["leaks"]]
            rows.append(f'<div class="rnd"><b>Round {r["round"]}</b> — ' + " · ".join(parts) + "</div>")
        fin = ("Re-check: nothing readable or audible in the clean copy." if rc["clean"] else
               "Something is still audible or readable — not sent, needs a person.")
        caught = " Hot Mic caught a gap in its own mask and closed it." if rc["widened"] and rc["clean"] else ""
        if rep.get("stress_shift_s"):
            caught += f" Stress test: mute shifted {rep['stress_shift_s']:g} s on purpose to mimic timestamp drift."
        if rep.get("tight_start"):
            caught += " (This run started with a tight mask, no safety margin, to show the loop.)"
        review.append(f'<section class="recheck{"" if rc["clean"] else " warn"}"><div><h2>Ember re-watched and '
                      f're-listened to the clean copy</h2><div class="fin{" ok" if rc["clean"] else ""}">{esc(fin + caught)}'
                      f'</div></div><div class="rounds">{"".join(rows)}</div></section>')
    body.append('<div id="review">' + "".join(review) + "</div>")
    where = {"server": "Saved to the local outbox: ", "static": "Replay: nothing was sent. ", "report": ""}[mode]
    clean_name = rep.get("clean_copy") or ""
    body.append(f'<div class="sent" id="sentbox" hidden><b>Report sent with the clean copy'
                f'{" (" + esc(clean_name) + ")" if clean_name else ""}</b><pre>{esc(recipient_report(rep, extras))}</pre>'
                f'<div class="path"><span id="sentpath">{esc(where + sent_path)}</span> No real email is sent by this page.</div></div>')
    can_send = mode not in ("report", "static") and (not held or (rc.get("clean", False) if rc["ran"] else False))
    orig = app.get("original_url")
    clean_url = app.get("clean_url")
    sample = "<b>Sample data</b>"
    if rep.get("replayed"):
        sample = esc(app.get("replay_note") or "Replay of a recorded run — no live model calls") + "<br><b>Sample data</b>"
    demo_off = ('<div class="sendnote">Sending is switched off in this demo: nothing leaves, nothing is stored.</div>'
                if mode == "static" else "")
    body.append(f'<footer><div class="sendwrap"><button class="send" id="send"{"" if can_send else " disabled"}>Send clean version</button>{demo_off}</div>'
                f'<button class="play" id="play"{"" if orig and mode != "report" else " disabled"}>Play original</button>'
                f'<div class="sample">{sample}</div></footer>')
    if orig:
        body.append(f'<dialog id="dlg"><form method="dialog"><button>✕</button></form>'
                    f'<video controls preload="none" src="{esc(orig)}" data-clean="{esc(clean_url or "")}"></video></dialog>')
    js = """
const MODE=%s, SENT_HEAD=%s, CLEAN_NAME=%s;
const send=document.getElementById('send');
const blocked=send&&send.disabled;
document.querySelectorAll('.chk').forEach(b=>b.addEventListener('click',()=>{b.classList.toggle('off');
 const on=!document.querySelector('.chk.off');
 if(send&&!blocked){send.disabled=!on;send.title=on?'':'Every moment must be removed before sending';}}));
function showSent(path){document.getElementById('review').hidden=true;document.getElementById('sentbox').hidden=false;
 document.getElementById('head').innerHTML=SENT_HEAD;document.getElementById('stamp').innerHTML='<div class="stamp ok">Sent — clean copy</div>';
 if(path)document.getElementById('sentpath').textContent='Saved to the local outbox: '+path+'.';
 if(CLEAN_NAME)document.getElementById('attname').textContent=CLEAN_NAME;
 const v=document.querySelector('dialog video');
 if(v&&v.dataset.clean){v.src=v.dataset.clean;document.getElementById('play').textContent='Play clean copy';}
 send.textContent='Sent';send.disabled=true;window.scrollTo(0,0);}
if(send)send.addEventListener('click',async()=>{
 if(MODE==='static'){showSent('');return;}
 send.disabled=true;send.textContent='Sending…';
 try{const r=await fetch('send',{method:'POST'});const d=await r.json();if(r.ok){showSent(d.path);}else{send.textContent='Failed';}}
 catch(e){send.textContent='Failed';}});
const play=document.getElementById('play'),dlg=document.getElementById('dlg');
if(play&&dlg)play.addEventListener('click',()=>{dlg.showModal();dlg.querySelector('video').play();});
""" % (json.dumps(mode), json.dumps(sent_head), json.dumps(clean_name))
    return ("<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            f"<title>Hot Mic — {esc(title)}</title><style>{CSS}</style></head><body><div class=wrap>"
            + "".join(body) + f"</div><script>{js if mode != 'report' else ''}</script></body></html>")


def page_data(rep: dict) -> str:
    """Machine-readable summary embedded for tests and the CLI."""
    return json.dumps({"moments": moments(rep), "recheck": recheck(rep)}, ensure_ascii=False)
