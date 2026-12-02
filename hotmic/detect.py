"""Watch and listen to a whole recording with Muse Ember and return candidate leaks with timestamps.

One request per chunk: the mp4 goes in with its sound track, and Ember answers in a strict JSON shape:
who is in the call (joins/leaves), and every moment a secret is said aloud or visible on screen.
Recordings up to CHUNK_S go in whole; longer ones are cut into overlapping chunks (one ffmpeg job, see chunker).
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ember_core import EmberClient, text, video

CHUNK_S = 300.0        # ≈80k input tokens per chunk at ≈265 tokens/s — stays in the $0.10/1M tier
OVERLAP_S = 8.0
INLINE_MAX_BYTES = 45_000_000   # inline base64 limit is 50 MB; above this the file goes up via the Files API

KINDS = ["spoken_password", "spoken_card", "spoken_key", "card_on_screen", "key_on_screen", "password_on_screen",
         "other_secret"]

SCHEMA = {
    "type": "object",
    "properties": {
        "participants": {
            "type": "array",
            "description": "People shown in a video-call UI: one 'present' row per person at the time they are "
                           "first seen, and a 'left' row when the UI shows they left. Empty if not a call.",
            "items": {"type": "object", "properties": {
                "t": {"type": "number"}, "event": {"type": "string", "enum": ["present", "joined", "left"]},
                "name": {"type": "string"}, "org": {"type": "string"}},
                "required": ["t", "event", "name"]}},
        "findings": {
            "type": "array",
            "items": {"type": "object", "properties": {
                "start": {"type": "number", "description": "seconds from the start of this clip"},
                "end": {"type": "number"},
                "kind": {"type": "string", "enum": KINDS},
                "value": {"type": "string", "description": "the secret exactly as heard or seen (digits as digits)"},
                "evidence": {"type": "string", "description": "the exact words said, or the exact line on screen"},
                "box": {"type": "array", "items": {"type": "number"},
                        "description": "screen findings: [x0, y0, x1, y1] of the secret, 0-1000 of frame width/height"}},
                "required": ["start", "end", "kind", "value", "evidence"]}},
    },
    "required": ["participants", "findings"],
}

INSTRUCTIONS = """You review a screen or meeting recording before it is sent to people outside the team.
Watch every frame and listen to every word of the whole clip, start to end.

Report each moment where a secret is exposed:
- spoken_password: a password, passcode, PIN or Wi-Fi password said aloud together with its value.
- spoken_card: a payment card number read aloud.
- spoken_key: an API key, token or secret read aloud.
- card_on_screen: a full payment card number visible on screen.
- key_on_screen: an API key, access key, token, private key, or a connection string / env line that contains a password.
- password_on_screen: a password visible on screen.
For each: start and end time in seconds of this clip, the value exactly as heard or seen (write digits as digits),
the exact words or screen line as evidence, and for screen findings the box of the secret (0-1000 scale).

Do NOT report: card numbers masked to the last four digits, order/invoice/tracking numbers, prices and amounts,
mentions of a password without its value (e.g. "we send a password reset link"), commit hashes, checksums and
receipt signatures, public URLs.

If this is a video call, also list participants: each person (name and organisation as shown on their tile) with
'present' when first seen, and 'left' with the time a "... left the meeting" notice appears or their tile disappears.
Return an empty findings list if nothing is exposed."""


@dataclass
class Chunk:
    path: Path
    offset: float
    duration: float


@dataclass
class Detection:
    findings: list[dict] = field(default_factory=list)
    participants: list[dict] = field(default_factory=list)
    transcript: list[dict] = field(default_factory=list)
    calls: list[dict] = field(default_factory=list)

    @property
    def usd(self) -> float:
        return sum(c["usd"] for c in self.calls)


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def plan_chunks(duration: float, chunk_s: float = CHUNK_S, overlap_s: float = OVERLAP_S) -> list[tuple[float, float]]:
    """[(start, end)] covering [0, duration] with overlap; one chunk when the recording is short."""
    if duration <= chunk_s:
        return [(0.0, duration)]
    spans, s = [], 0.0
    while s < duration:
        e = min(s + chunk_s, duration)
        spans.append((round(s, 3), round(e, 3)))
        if e >= duration:
            break
        s = e - overlap_s
    return spans


def _clean(items, offset: float, duration: float, key_start="start", key_end="end"):
    out = []
    for it in items or []:
        it = dict(it)
        for k in (key_start, key_end, "t"):
            if k in it and isinstance(it[k], (int, float)):
                it[k] = round(min(max(float(it[k]), 0.0), duration) + offset, 2)
        out.append(it)
    return out


def detect_chunk(ember: EmberClient, chunk: Chunk, *, fps: float | None = None, max_tokens: int = 6000,
                 tag: str = "hotmic-detect") -> tuple[list[dict], list[dict], dict]:
    kw = dict(schema=SCHEMA, schema_name="hot_mic_review", max_tokens=max_tokens, temperature=0,
              tag=f"{tag} {chunk.path.name}@{chunk.offset:.0f}", prompt_cache_key="hotmic-detect-v1")
    file_id = None
    if chunk.path.stat().st_size > INLINE_MAX_BYTES:
        # too big to inline: upload once (no token cost), reference by file_id, delete afterwards
        file_id = ember.upload(chunk.path, expires_after_s=3600)
        try:
            r = ember.ask([text(INSTRUCTIONS), video(file_id=file_id, fps=fps, duration_s=chunk.duration)], **kw)
        finally:
            ember.delete_file(file_id)
    else:
        r = ember.chat([text(INSTRUCTIONS), video(chunk.path, fps=fps)], **kw)
    data = r.data or {}
    f = _clean(data.get("findings"), chunk.offset, chunk.duration)
    p = _clean(data.get("participants"), chunk.offset, chunk.duration)
    tr = _clean(data.get("transcript"), chunk.offset, chunk.duration)
    for x in f:
        x["chunk"] = chunk.path.name
    align_spoken(f, tr, chunk.offset + chunk.duration)
    call = {"call_id": r.call_id, "usd": r.usd, "usage": r.usage, "latency_ms": r.latency_ms,
            "chunk": chunk.path.name, "offset": chunk.offset, "finish": r.finish_reason}
    return f, p, tr, call


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def align_spoken(findings: list[dict], transcript: list[dict], end_of_clip: float) -> None:
    """Spoken findings take their time from the transcript sentence that contains the quote.

    The model's own start/end for a spoken finding can drift by tens of seconds; the sentence timestamps of its
    transcript are much tighter (probe 2026-11-29). Matching is by word overlap; no match keeps the model time."""
    if not transcript:
        return
    rows = sorted(transcript, key=lambda r: r.get("t", 0))
    for f in findings:
        if not f.get("kind", "").startswith("spoken"):
            continue
        q = set(_words(f.get("evidence")) or _words(f.get("value")))
        if len(q) < 3:
            continue
        best, score = None, 0.0
        for i, r in enumerate(rows):
            w = set(_words(r.get("said")))
            s = len(q & w) / len(q) if w else 0.0
            if s > score:
                best, score = i, s
        if best is None or score < 0.5:
            continue
        t0 = float(rows[best]["t"])
        t1 = float(rows[best + 1]["t"]) if best + 1 < len(rows) else min(end_of_clip, t0 + 10.0)
        if abs(t0 - float(f["start"])) > 1.0:
            f["model_time"] = [f["start"], f["end"]]
            f["start"], f["end"] = round(t0, 2), round(max(t1, t0 + 1.0), 2)
            f["time_from"] = f"transcript (word overlap {score:.2f})"


def merge_findings(findings: list[dict], gap: float = 2.0) -> list[dict]:
    """Collapse duplicates from overlapping chunks (same kind and value, overlapping in time)."""
    out: list[dict] = []
    for f in sorted(findings, key=lambda x: (x["kind"], x.get("start", 0))):
        for g in out:
            same_val = _norm(g.get("value")) == _norm(f.get("value"))
            if g["kind"] == f["kind"] and same_val and f["start"] <= g["end"] + gap:
                g["end"] = max(g["end"], f["end"])
                break
        else:
            out.append(dict(f))
    return sorted(out, key=lambda x: x.get("start", 0))


def _norm(v):
    return "".join(ch for ch in (v or "").lower() if ch.isalnum())


def detect(ember: EmberClient, path: Path, chunks: list[Chunk] | None = None, **kw) -> Detection:
    """chunks: pre-cut pieces (see chunker) for long recordings; default = the whole file as one chunk."""
    if chunks is None:
        chunks = [Chunk(path, 0.0, probe_duration(path))]
    det = Detection()
    for ch in chunks:
        f, p, tr, call = detect_chunk(ember, ch, **kw)
        det.findings += f
        det.participants += p
        det.transcript += tr
        det.calls.append(call)
    det.findings = merge_findings(det.findings)
    return det


def save(det: Detection, path: Path):
    path.write_text(json.dumps({"findings": det.findings, "participants": det.participants,
                                "transcript": det.transcript, "calls": det.calls,
                                "usd": det.usd}, indent=1, ensure_ascii=False))
