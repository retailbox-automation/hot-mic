"""Spoken secrets with timestamps that code can trust — Hot Mic's schema on top of ember_core.listen.

Platform finding (2026-11-29, pbp corpus): Ember's own timestamps for SPEECH drift — a PIN said at 158 s came
back at 111 s on the whole mp4, 127.5 s on a 60-s chunk, 113 s on the whole audio track — while on-screen events
from frames were exact to the second. So speech is localised by code: the audio track is sliced into short
overlapping windows (ember_core.listen, pure Python), Ember listens to each window, and the absolute time is
the window's own offset plus a few seconds inside it. Audio is ~9 tokens/s, so a window costs ~$0.00015.
"""
from __future__ import annotations

from pathlib import Path

from ember_core import EmberClient
from ember_core import listen as core_listen

WIN_S = 10.0
HOP_S = 7.0

SCHEMA = {
    "type": "object",
    "properties": {
        "said": {"type": "string", "description": "everything said in the clip"},
        "findings": {"type": "array", "items": {"type": "object", "properties": {
            "t": {"type": "number", "description": "seconds from the start of THIS clip"},
            "kind": {"type": "string", "enum": ["spoken_password", "spoken_card", "spoken_key"]},
            "value": {"type": "string"}, "evidence": {"type": "string"}},
            "required": ["t", "kind", "value", "evidence"]}}},
    "required": ["said", "findings"],
}
INSTRUCTIONS = ("Listen to this short audio clip. Return everything said, and any secret said aloud: a password, "
                "passcode, PIN or Wi-Fi password with its value, a payment card number, or an API key or token. "
                "t = seconds from the start of THIS clip. Write digits as digits. Do not report a mention of a "
                "password without its value.")

windows = core_listen.windows
merge = core_listen.merge


def _digits(f: dict) -> str:
    from .verify import words_to_digits
    return words_to_digits(f.get("value", "")) or words_to_digits(f.get("evidence", ""))


def stitch_numbers(findings: list[dict], max_gap: float = HOP_S + 3.0) -> list[dict]:
    """A card number read across a window boundary comes back as two pieces in two windows (possibly as different
    kinds): '353011133330' + '111333300000'. Join consecutive digit pieces on their longest overlap; keep the join
    only if it is a valid card number (ho1 2026-11-29, h05)."""
    from .verify import check_card
    nums = sorted([f for f in findings if f.get("kind", "").startswith("spoken") and len(_digits(f)) >= 6],
                  key=lambda f: f["start"])
    used, out = set(), []
    for i, a in enumerate(nums):
        for b in nums[i + 1:]:
            if id(a) in used or id(b) in used or b["start"] - a["start"] > max_gap:
                continue
            da, db = _digits(a), _digits(b)
            joined = None
            # the piece heard at the end of the earlier window can carry a LATER start than the next window's piece
            for x, y in ((da, db), (db, da)):
                k = max((k for k in range(4, min(len(x), len(y)) + 1) if x[-k:] == y[:k]), default=0)
                if k and check_card(x + y[k:])[0] and not check_card(x)[0]:
                    joined = x + y[k:]
                    break
            if joined:
                used.update({id(a), id(b)})
                out.append({**a, "kind": "spoken_card", "value": joined, "end": max(a["end"], b["end"]),
                            "evidence": f"{a.get('evidence', '')} … {b.get('evidence', '')}",
                            "windows": sorted(set(a.get("windows", []) + b.get("windows", []))),
                            "stitched": [da, db]})
    return [f for f in findings if id(f) not in used] + out


def listen(ember: EmberClient, wav: Path, work_dir: Path, *, win: float = WIN_S, hop: float = HOP_S,
           workers: int = 4, tag: str = "hotmic-listen") -> dict:
    res = core_listen.listen(ember, wav, work_dir, schema=SCHEMA, instructions=INSTRUCTIONS, win=win, hop=hop,
                             workers=workers, schema_name="hot_mic_listen", tag=tag,
                             prompt_cache_key="hotmic-listen-v1")
    _retry_failed(ember, wav, work_dir, res, tag)
    for w in res["windows"]:
        w["said"] = (w.get("data") or {}).get("said", "")
    # stitch numbers on the RAW per-window findings: the merge keeps only the longest piece and drops the other
    raw = [f for w in res["windows"] for f in w.get("findings", [])]
    res["findings"] = sorted(merge(stitch_numbers(raw)), key=lambda f: f["start"])
    return res


def _retry_failed(ember: EmberClient, wav: Path, work_dir: Path, res: dict, tag: str) -> None:
    """One more try for a window whose answer was not valid JSON (v7 nc1 140-150 s); budget refusals stay failed."""
    from ember_core import EmberError, audio, text
    from ember_core.listen import default_parse, read_pcm, write_window
    retry = [f for f in res["failed"] if f["why"] != "budget"]
    if not retry:
        return
    pcm, sr = read_pcm(wav)
    for f in retry:
        w = next(x for x in res["windows"] if x["k"] == f["k"])
        p = Path(work_dir) / f"{Path(wav).stem}_w{f['k']:03d}_retry.wav"
        write_window(pcm, sr, f["a"], f["b"], p)
        try:
            r = ember.chat([text(INSTRUCTIONS), audio(p, duration_s=f["b"] - f["a"])], schema=SCHEMA,
                           schema_name="hot_mic_listen", max_tokens=1400, temperature=0,
                           tag=f"{tag} {Path(wav).stem}@{f['a']:g} retry")
        except EmberError as e:
            w["retry_error"] = str(e)[:200]
            continue
        d = r.data if isinstance(r.data, dict) else {}
        w.update({"data": d, "findings": default_parse(d, f["a"], f["b"], f["k"]), "usd": r.usd,
                  "call_id": r.call_id, "usage": r.usage, "retried": w.pop("failed")})
        res["calls"].append({"call_id": r.call_id, "usd": r.usd, "usage": r.usage, "chunk": f"audio@{f['a']} retry"})
        res["usd"] += r.usd
    res["failed"] = [{"k": x["k"], "a": x["a"], "b": x["b"], "why": x["failed"]} for x in res["windows"] if "failed" in x]
    res["complete"] = not res["failed"]
