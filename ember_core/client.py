"""EmberClient — the one way every lane calls muse-ember-1.0.

Every call: estimate the worst-case cost → reserve it against the shared ledger (hard
stop) → POST with retries → write the real usage and $ to spend/<lane>.jsonl and a
redacted line to trace/<lane>.jsonl.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterable

from . import parts as P
from .keys import PROJECT_DIR, load_credentials
from .ledger import Ledger, utc_now
from .pricing import CONTEXT_WINDOW, MODEL, cost_tokens, cost_usage, normalize_usage, to_float

# ---- pre-call estimate constants -----------------------------------------
# The free /responses/input_tokens count does NOT count media at all: a 34 s audio clip,
# a 60 s video and a 143 s video all counted 166-215 tokens (probes 2026-11-29), while the
# 60 s video was billed 15,892 prompt tokens. So media is estimated from its own size:
AUDIO_TOKENS_PER_S = 9      # probe 2026-11-29: 34 s wav billed 454 prompt tokens, ~150 of them text
VIDEO_TOKENS_PER_S = 265    # HOTMIC probe 2026-11-29T02:58Z: 60.1 s mp4 with sound billed 15,892
# Images: billed by 28-px tiles. Journal 2026-11-29 (9 HOTMIC relook calls, same 72-token prompt):
# 1920x1080 -> 2,763 prompt = ceil(1920/28)*ceil(1080/28) 2,691 + 72; 1280x720 -> 1,268 = 1,196 + 72.
IMAGE_TILE_PX = 28
IMAGE_OVERHEAD_TOKENS = 64  # per-image wrapper allowance on top of the tiles (before MEDIA_SAFETY)
IMAGE_TOKENS = 3000         # size unknown (url / file_id / unreadable header): a 1080p frame plus margin
PDF_PAGE_TOKENS = 2200      # not measured yet: conservative default per page (text + page image)
PDF_MAX_PAGES = 100         # the API reads text of the first 100 pages (/docs/file-handling)
MEDIA_SAFETY = 1.5          # margin on every media estimate
TEXT_SAFETY = 1.2           # margin on the server count of the text part
RETRY_NOT_BILLED = {429, 502, 503}   # rejected before inference
RETRY_MAYBE_BILLED = {500}           # e.g. model output parsing failure after inference
NO_RETRY_MAYBE_BILLED = {504}        # docs: the same request will time out again

Transport = Callable[[str, str, dict, bytes | None, float], tuple[int, dict, bytes]]


def image_tokens(width: int | None, height: int | None) -> tuple[int, str]:
    """Expected input tokens of one image before the safety margin, and a note for the journal."""
    if width and height:
        tiles = math.ceil(width / IMAGE_TILE_PX) * math.ceil(height / IMAGE_TILE_PX)
        return tiles + IMAGE_OVERHEAD_TOKENS, f"image {width}x{height}"
    return IMAGE_TOKENS, "image ?px"


class EmberError(RuntimeError):
    pass


class EmberHTTPError(EmberError):
    def __init__(self, status: int, body: str, call_id: str):
        super().__init__(f"HTTP {status} (call {call_id}): {body[:500]}")
        self.status, self.body, self.call_id = status, body, call_id


class EmberSchemaError(EmberError):
    def __init__(self, message: str, result: "EmberResult"):
        super().__init__(message)
        self.result = result


class TransportError(EmberError):
    pass


class EmberEstimateError(EmberError):
    """The cost of a call cannot be bounded (e.g. no ffprobe, or a remote clip without duration_s)."""


def ffprobe_duration(path: str) -> float:
    """Media duration in seconds via local ffprobe (a light metadata read)."""
    exe = shutil.which("ffprobe")
    if not exe:
        raise EmberEstimateError("ffprobe not found: cannot bound the cost of an audio/video call")
    r = subprocess.run([exe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, timeout=60)
    try:
        d = float(r.stdout.strip())
    except ValueError:
        raise EmberEstimateError(f"ffprobe could not read the duration of {Path(path).name}") from None
    if d <= 0:
        raise EmberEstimateError(f"ffprobe returned duration {d} for {Path(path).name}")
    return d


@dataclass
class EmberResult:
    text: str | None
    data: Any
    usage: dict
    usd: float
    finish_reason: str | None
    call_id: str
    latency_ms: int
    raw: dict = field(repr=False, default_factory=dict)

    @property
    def truncated(self) -> bool:
        return self.finish_reason in ("length", "max_output_tokens", "incomplete")


def urllib_transport(method: str, url: str, headers: dict, body: bytes | None, timeout: float):
    rq = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise TransportError(f"{type(e).__name__}: {e}") from None


_REDACT = [
    (re.compile(r"LLM_[A-Za-z0-9_\-]{8,}"), "[REDACTED_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"), "[REDACTED_KEY]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{8,}"), "Bearer [REDACTED]"),
    (re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|token|pin)\b(\s*[:=]\s*)\S+"), r"\1\2[REDACTED]"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[REDACTED_NUMBER]"),
]


def redact(s: str | None, limit: int = 400) -> str | None:
    if s is None:
        return None
    for rx, rep in _REDACT:
        s = rx.sub(rep, s)
    return s if len(s) <= limit else s[:limit] + f"…(+{len(s) - limit} chars)"


class EmberClient:
    def __init__(self, lane: str, lane_budget_usd: float | str | Decimal, *,
                 api_key: str | None = None, base_url: str | None = None,
                 transport: Transport | None = None,
                 spend_dir: str | Path | None = None, trace_dir: str | Path | None = None,
                 global_cap_usd: float | str | Decimal = "8.00",
                 model: str = MODEL, timeout: float = 180.0, max_retries: int = 5,
                 reasoning_effort: str = "minimal", max_tokens: int = 4000,
                 prompt_cache_key: str | None = None,
                 duration_probe: Callable[[str], float] | None = None, estimate: str = "auto",
                 trace_content: str = "prompt", sleep: Callable[[float], None] = time.sleep):
        if estimate not in ("auto", "count", "heuristic"):
            raise ValueError("estimate must be auto|count|heuristic")
        if trace_content not in ("none", "prompt", "full"):
            raise ValueError("trace_content must be none|prompt|full")
        self.lane = lane
        self.ledger = Ledger(spend_dir or PROJECT_DIR / "spend", trace_dir or PROJECT_DIR / "trace",
                             lane, lane_budget_usd, global_cap_usd)
        self._key = api_key
        self._base = (base_url or "").rstrip("/") or None
        self.transport = transport or urllib_transport
        self.model, self.timeout, self.max_retries = model, timeout, max_retries
        self.reasoning_effort, self.max_tokens = reasoning_effort, max_tokens
        self.prompt_cache_key = prompt_cache_key
        self.duration_probe = duration_probe or ffprobe_duration
        self.estimate_mode, self.trace_content = estimate, trace_content
        self.sleep = sleep
        self.stats = {"calls": 0, "count_calls": 0, "retries": 0}

    def __repr__(self):
        return f"EmberClient(lane={self.lane!r}, model={self.model!r})"

    # ---- plumbing -----------------------------------------------------
    def _creds(self) -> tuple[str, str]:
        if not self._key:
            key, base = load_credentials()
            self._key = key
            self._base = self._base or base
        return self._key, self._base or "https://api.meta.ai/v1"

    def _send(self, method: str, path: str, body: dict | bytes | None, content_type: str = "application/json"):
        key, base = self._creds()
        headers = {"Authorization": f"Bearer {key}"}
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            headers["Content-Type"] = content_type
        return self.transport(method, base + path, headers, data, self.timeout)

    def _backoff(self, attempt: int, headers: dict) -> float:
        base = 0.5 * (2 ** attempt)
        delay = base + random.uniform(0, base)
        ra = headers.get("retry-after")
        if ra:
            try:
                delay = max(delay, float(ra))
            except ValueError:
                pass
        return min(delay, 90.0)

    # ---- request building --------------------------------------------
    @staticmethod
    def _messages(parts_or_messages, system: str | None) -> list[dict]:
        """Accept a list of parts (one user turn) or a list of {"role", "content"} messages."""
        items = list(parts_or_messages)
        if items and isinstance(items[0], dict) and "role" in items[0]:
            msgs = [{"role": m["role"], "content": m["content"] if isinstance(m["content"], str)
                     else [P.coerce(c) for c in m["content"]]} for m in items]
        else:
            msgs = [{"role": "user", "content": [P.coerce(x) for x in items]}]
        if system:
            msgs.insert(0, {"role": "system", "content": system})
        return msgs

    @staticmethod
    def _all_parts(msgs: list[dict]) -> list[P.Part]:
        out = []
        for m in msgs:
            out.extend([P.text(m["content"])] if isinstance(m["content"], str) else m["content"])
        return out

    @staticmethod
    def _chat_messages(msgs):
        return [{"role": m["role"], "content": m["content"] if isinstance(m["content"], str)
                 else [p.chat() for p in m["content"]]} for m in msgs]

    @staticmethod
    def _responses_input(msgs):
        out = []
        for m in msgs:
            content = [P.text(m["content"]).responses()] if isinstance(m["content"], str) \
                else [p.responses() for p in m["content"]]
            if m["role"] == "assistant":
                content = [{"type": "output_text", "text": c.get("text", "")} for c in content]
            out.append({"type": "message", "role": m["role"], "content": content})
        return out

    # ---- estimate -----------------------------------------------------
    def count_input_tokens(self, parts_or_messages, *, system: str | None = None) -> int:
        """Free server-side count (Responses rendering). It does not count media; see VIDEO_TOKENS_PER_S."""
        msgs = self._messages(parts_or_messages, system)
        return self._count(self._responses_input(msgs))

    def _count(self, responses_input: list[dict]) -> int:
        for attempt in range(self.max_retries + 1):
            try:
                status, headers, raw = self._send("POST", "/responses/input_tokens",
                                                  {"model": self.model, "input": responses_input})
            except TransportError:
                status, headers, raw = 0, {}, b""
            self.stats["count_calls"] += 1
            if status == 200:
                d = json.loads(raw)
                n = d.get("input_tokens", (d.get("usage") or {}).get("input_tokens"))
                if n is not None:
                    return int(n)
                raise EmberError(f"unexpected input_tokens response keys: {sorted(d)}")
            if status and status not in RETRY_NOT_BILLED | RETRY_MAYBE_BILLED:
                raise EmberHTTPError(status, raw.decode(errors="replace"), "count")
            if attempt < self.max_retries:
                self.sleep(self._backoff(attempt, headers))
        raise EmberError("input token count failed after retries")

    @staticmethod
    def _heuristic(parts: list[P.Part]) -> int:
        """Deliberately pessimistic; used for text-only calls or when counting fails."""
        n = 300  # request scaffolding
        for p in parts:
            if p.kind == "text":
                n += len((p.text or "").encode()) // 2 + 1
            elif p.data_b64:
                n += len(p.data_b64) // 4
            else:  # remote/file_id media: size unknown, assume a large block
                n += 200_000
        return min(n, CONTEXT_WINDOW)

    def _duration(self, p: P.Part) -> float:
        if p.meta.get("duration_s"):
            return float(p.meta["duration_s"])
        if p.meta.get("path") and os.path.exists(p.meta["path"]):
            return self.duration_probe(p.meta["path"])
        if p.data_b64:
            suffix = ".mp4" if p.kind == "video" else (".mp3" if p.audio_format == "mp3" else ".wav")
            with tempfile.NamedTemporaryFile(suffix=suffix) as fh:
                fh.write(base64.b64decode(p.data_b64))
                fh.flush()
                return self.duration_probe(fh.name)
        raise EmberEstimateError(f"{p.kind} by file_id/url: pass duration_s= so the cost can be bounded")

    def _media_tokens(self, p: P.Part) -> tuple[int, str]:
        if p.kind in ("audio", "video"):
            d = self._duration(p)
            rate = AUDIO_TOKENS_PER_S if p.kind == "audio" else VIDEO_TOKENS_PER_S
            return math.ceil(d * rate * MEDIA_SAFETY), f"{p.kind} {d:.1f}s"
        if p.kind == "image":
            n, note = image_tokens(p.meta.get("width"), p.meta.get("height"))
            return math.ceil(n * MEDIA_SAFETY), note
        pages = min(int(p.meta.get("pages") or PDF_MAX_PAGES), PDF_MAX_PAGES)
        return math.ceil(pages * PDF_PAGE_TOKENS * MEDIA_SAFETY), f"pdf {pages}p"

    def _estimate(self, msgs: list[dict]) -> tuple[int, str]:
        """Worst-case input tokens: text part (server count ×1.2, or a pessimistic heuristic) plus
        each media part sized by duration / pages / count (×1.5). Raises EmberEstimateError when
        a media part cannot be sized — never a zero estimate."""
        parts = self._all_parts(msgs)
        media = [p for p in parts if p.kind != "text"]
        texts = [p for p in parts if p.kind == "text"]
        media_tokens, notes = 0, []
        for p in media:
            n, note = self._media_tokens(p)
            media_tokens += n
            notes.append(note)
        if self.estimate_mode == "heuristic" or (self.estimate_mode == "auto" and not media):
            text_tokens, how = self._heuristic(texts), "text heuristic"
        else:
            text_only = [{"role": m["role"], "content": m["content"] if isinstance(m["content"], str)
                          else [p for p in m["content"] if p.kind == "text"]} for m in msgs]
            text_only = [m for m in text_only if m["content"]]
            try:
                text_tokens = math.ceil(self._count(self._responses_input(text_only)) * TEXT_SAFETY) \
                    if text_only else 300
                how = f"text count×{TEXT_SAFETY:g}"
            except EmberError:
                text_tokens, how = self._heuristic(texts), "text heuristic-fallback"
        method = how + ("; " + ", ".join(notes) + f" ×{MEDIA_SAFETY:g}" if notes else "")
        return min(text_tokens + media_tokens, CONTEXT_WINDOW), method

    # ---- public calls -------------------------------------------------
    def chat(self, parts_or_messages: Iterable, *, system: str | None = None, schema: dict | None = None,
             schema_name: str = "result", strict: bool = False, max_tokens: int | None = None,
             reasoning_effort: str | None = None, prompt_cache_key: str | None = None,
             temperature: float | None = None, extra: dict | None = None, tag: str | None = None) -> EmberResult:
        msgs = self._messages(parts_or_messages, system)
        max_out = max_tokens or self.max_tokens
        body = {"model": self.model, "messages": self._chat_messages(msgs), "max_tokens": max_out,
                "reasoning_effort": reasoning_effort or self.reasoning_effort}
        pck = prompt_cache_key or self.prompt_cache_key
        if pck:
            body["prompt_cache_key"] = pck
        if temperature is not None:
            body["temperature"] = temperature
        if schema:
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": schema_name, "schema": schema, "strict": strict}}
        body.update(extra or {})
        return self._call("/chat/completions", body, msgs, max_out, schema is not None, tag)

    def respond(self, parts_or_messages: Iterable, *, instructions: str | None = None, schema: dict | None = None,
                schema_name: str = "result", strict: bool = False, max_tokens: int | None = None,
                reasoning_effort: str | None = None, prompt_cache_key: str | None = None,
                temperature: float | None = None, extra: dict | None = None, tag: str | None = None) -> EmberResult:
        """Responses API (needed for file_id / file_url media). store=false by default."""
        msgs = self._messages(parts_or_messages, None)
        max_out = max_tokens or self.max_tokens
        body = {"model": self.model, "input": self._responses_input(msgs), "max_output_tokens": max_out,
                "reasoning": {"effort": reasoning_effort or self.reasoning_effort}, "store": False}
        if instructions:
            body["instructions"] = instructions
        pck = prompt_cache_key or self.prompt_cache_key
        if pck:
            body["prompt_cache_key"] = pck
        if temperature is not None:
            body["temperature"] = temperature
        if schema:
            body["text"] = {"format": {"type": "json_schema", "name": schema_name, "schema": schema, "strict": strict}}
        body.update(extra or {})
        est_msgs = ([{"role": "system", "content": instructions}] if instructions else []) + msgs
        return self._call("/responses", body, est_msgs, max_out, schema is not None, tag)

    def ask(self, parts_or_messages: Iterable, **kw) -> EmberResult:
        """Chat Completions unless a part needs the Responses API (file_id / remote audio or PDF)."""
        msgs = self._messages(parts_or_messages, None)
        needs_responses = any(p.file_id or (p.url and p.kind in ("audio", "pdf", "file"))
                              for p in self._all_parts(msgs))
        if needs_responses:
            if "system" in kw:
                kw["instructions"] = kw.pop("system")
            return self.respond(parts_or_messages, **kw)
        return self.chat(parts_or_messages, **kw)

    # ---- the guarded call --------------------------------------------
    def _record(self, call_id, endpoint, status, attempt, latency_ms, usage, usd: Decimal, billed, est_in,
                est_usd, est_how, body, tag, headers, finish=None):
        rec = {"ts": utc_now(), "call_id": call_id, "lane": self.lane, "model": self.model, "endpoint": endpoint,
               "status": status, "attempt": attempt, "latency_ms": latency_ms, "usage": usage,
               "usd": to_float(usd), "billed": billed, "est_input_tokens": est_in, "est_usd_max": to_float(est_usd),
               "est_method": est_how, "reasoning_effort": body.get("reasoning_effort") or
               (body.get("reasoning") or {}).get("effort"),
               "max_tokens": body.get("max_tokens") or body.get("max_output_tokens"),
               "prompt_cache_key": body.get("prompt_cache_key"), "finish_reason": finish,
               "request_id": (headers or {}).get("x-request-id")}
        if tag is not None:
            rec["tag"] = tag
        return rec

    def _trace(self, rec: dict, msgs: list[dict], text_out: str | None) -> dict:
        if self.trace_content == "none":
            return dict(rec)
        req = []
        for m in msgs:
            items = [P.text(m["content"])] if isinstance(m["content"], str) else m["content"]
            desc = []
            for p in items:
                d = p.describe()
                if p.kind == "text":
                    d["text"] = redact(p.text)
                desc.append(d)
            req.append({"role": m["role"], "content": desc})
        out = {"chars": len(text_out or ""),
               "sha256": hashlib.sha256((text_out or "").encode()).hexdigest()[:16]}
        if self.trace_content == "full":
            out["text"] = redact(text_out, 2000)
        return {**rec, "request": req, "output": out}

    def _call(self, endpoint, body, msgs, max_out, want_json, tag) -> EmberResult:
        call_id = uuid.uuid4().hex[:12]
        est_in, est_how = self._estimate(msgs)
        est_usd = cost_tokens(est_in, max_out)
        rid = self.ledger.reserve(est_usd)
        try:
            for attempt in range(self.max_retries + 1):
                t0 = time.monotonic()
                try:
                    status, headers, raw = self._send("POST", endpoint, body)
                except TransportError as e:
                    ms = int((time.monotonic() - t0) * 1000)
                    # The server may have run (and billed) the request: count the worst case.
                    rec = self._record(call_id, endpoint, "transport_error", attempt, ms, None, est_usd, "unknown",
                                       est_in, est_usd, est_how, body, tag, {})
                    rec["error"] = str(e)[:200]
                    self.ledger.settle(rid, rec, self._trace(rec, msgs, None))
                    rid = None
                    if attempt >= self.max_retries:
                        raise
                    self.stats["retries"] += 1
                    self.sleep(self._backoff(attempt, {}))
                    rid = self.ledger.reserve(est_usd)
                    continue
                ms = int((time.monotonic() - t0) * 1000)
                self.stats["calls"] += 1
                if status == 200:
                    resp = json.loads(raw)
                    usage = resp.get("usage") or {}
                    usd = cost_usage(usage)
                    text_out, finish = self._extract(endpoint, resp)
                    rec = self._record(call_id, endpoint, 200, attempt, ms, usage, usd, "yes", est_in, est_usd,
                                       est_how, body, tag, headers, finish)
                    self.ledger.settle(rid, rec, self._trace(rec, msgs, text_out))
                    rid = None
                    result = EmberResult(text_out, None, usage, to_float(usd), finish, call_id, ms, resp)
                    if want_json:
                        try:
                            result.data = json.loads(text_out or "")
                        except ValueError:
                            hint = " (output budget used up — raise max_tokens or lower reasoning_effort)" \
                                if result.truncated else ""
                            raise EmberSchemaError(f"call {call_id}: response is not valid JSON{hint}", result)
                    return result
                err = raw.decode(errors="replace")
                maybe_billed = status in RETRY_MAYBE_BILLED | NO_RETRY_MAYBE_BILLED
                rec = self._record(call_id, endpoint, status, attempt, ms, None,
                                   est_usd if maybe_billed else Decimal(0), "unknown" if maybe_billed else "no",
                                   est_in, est_usd, est_how, body, tag, headers)
                rec["error"] = redact(err, 300)
                retry = status in RETRY_NOT_BILLED | RETRY_MAYBE_BILLED and attempt < self.max_retries
                if maybe_billed:
                    self.ledger.settle(rid, rec, self._trace(rec, msgs, None))
                    rid = self.ledger.reserve(est_usd) if retry else None
                else:
                    self.ledger.settle(None, rec, self._trace(rec, msgs, None))  # keep the reservation
                if not retry:
                    raise EmberHTTPError(status, err, call_id)
                self.stats["retries"] += 1
                self.sleep(self._backoff(attempt, headers))
            raise EmberError("unreachable")
        finally:
            self.ledger.release(rid)

    @staticmethod
    def _extract(endpoint: str, resp: dict) -> tuple[str | None, str | None]:
        if endpoint == "/chat/completions":
            ch = (resp.get("choices") or [{}])[0]
            return (ch.get("message") or {}).get("content"), ch.get("finish_reason")
        texts = []
        for item in resp.get("output") or []:
            if item.get("type") == "message":
                texts += [c.get("text", "") for c in item.get("content") or [] if c.get("type") == "output_text"]
        text_out = "".join(texts) if texts else resp.get("output_text")
        finish = resp.get("status")
        if finish == "incomplete":
            finish = (resp.get("incomplete_details") or {}).get("reason") or "incomplete"
        return text_out, finish

    # ---- files --------------------------------------------------------
    def upload(self, path: str | Path, *, purpose: str = "user_data", expires_after_s: int | None = None) -> str:
        """Files API upload (no token cost). Returns the file id; logged with $0."""
        p = Path(path)
        boundary = "----ember" + uuid.uuid4().hex
        fields = [("purpose", purpose)]
        if expires_after_s:
            fields += [("expires_after[anchor]", "created_at"), ("expires_after[seconds]", str(expires_after_s))]
        chunks = []
        for k, v in fields:
            chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        import mimetypes
        mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{p.name}"\r\n'
                      f"Content-Type: {mime}\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode())
        t0 = time.monotonic()
        status, headers, raw = self._send("POST", "/files", b"".join(chunks), f"multipart/form-data; boundary={boundary}")
        ms = int((time.monotonic() - t0) * 1000)
        rec = {"ts": utc_now(), "call_id": uuid.uuid4().hex[:12], "lane": self.lane, "model": None,
               "endpoint": "/files", "status": status, "latency_ms": ms, "usage": None, "usd": 0.0, "billed": "no",
               "file": {"name": p.name, "bytes": p.stat().st_size}}
        if status != 200:
            rec["error"] = redact(raw.decode(errors="replace"), 300)
        self.ledger.settle(None, rec, dict(rec))
        if status != 200:
            raise EmberHTTPError(status, raw.decode(errors="replace"), rec["call_id"])
        return json.loads(raw)["id"]

    def delete_file(self, file_id: str) -> bool:
        status, _, _ = self._send("DELETE", f"/files/{file_id}", None)
        return status == 200

    def spend(self) -> dict:
        t = self.ledger.totals()
        return {k: to_float(v) for k, v in t.items()}
