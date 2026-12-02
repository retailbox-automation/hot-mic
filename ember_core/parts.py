"""Content parts that render to either Chat Completions or Responses API shapes.

Formats per https://dev.meta.ai/docs/media-understanding and /docs/file-handling (read 2026-11-29):
images jpeg/png/gif/webp (50 MB inline), audio wav/mp3, video mp4, PDF (text of the first
100 pages + images of the first 50). Large media is better uploaded once (Files API) and
referenced by file_id.
"""
from __future__ import annotations

import base64
import hashlib
import mimetypes
import re
from dataclasses import dataclass, field
from pathlib import Path

INLINE_LIMIT = 50_000_000
_AUDIO_FMT = {".wav": "wav", ".mp3": "mp3"}


@dataclass
class Part:
    kind: str                      # text | image | audio | video | pdf | file
    text: str | None = None
    data_b64: str | None = None    # inline bytes
    mime: str | None = None
    url: str | None = None         # public URL
    file_id: str | None = None     # Files API id
    filename: str | None = None
    audio_format: str | None = None
    meta: dict = field(default_factory=dict)  # size, sha256 — goes to the trace instead of the bytes

    # ---- rendering ----------------------------------------------------
    def _data_url(self) -> str:
        return f"data:{self.mime};base64,{self.data_b64}"

    def chat(self) -> dict:
        k = self.kind
        if k == "text":
            return {"type": "text", "text": self.text}
        if k == "image":
            if self.file_id:
                raise ValueError("Chat Completions takes images as URL/base64; use endpoint='responses' for file_id")
            return {"type": "image_url", "image_url": {"url": self.url or self._data_url()}}
        if k == "audio":
            if self.file_id or self.url:
                raise ValueError("Chat Completions takes audio inline; use endpoint='responses' for file_id/url")
            return {"type": "input_audio", "input_audio": {"data": self.data_b64, "format": self.audio_format}}
        if k == "video":
            if self.file_id:
                raise ValueError("use endpoint='responses' for an uploaded video (file_id)")
            v = {"url": self.url or self._data_url()}
            if self.meta.get("fps"):
                v["fps"] = self.meta["fps"]
            return {"type": "video_url", "video_url": v}
        if k in ("pdf", "file"):
            if self.file_id or self.url:
                raise ValueError("use endpoint='responses' for file_id/file_url documents")
            return {"type": "file", "file": {"filename": self.filename or "document.pdf", "file_data": self._data_url()}}
        raise ValueError(f"unknown part kind {k}")

    def responses(self) -> dict:
        k = self.kind
        if k == "text":
            return {"type": "input_text", "text": self.text}
        if k == "image":
            if self.file_id:
                return {"type": "input_image", "file_id": self.file_id}
            return {"type": "input_image", "image_url": self.url or self._data_url()}
        if k == "audio":
            if self.file_id:
                return {"type": "input_audio", "file_id": self.file_id}
            if self.url:
                return {"type": "input_audio", "audio_url": self.url}
            return {"type": "input_audio", "input_audio": {"data": self.data_b64, "format": self.audio_format}}
        if k == "video":
            if self.file_id:
                return {"type": "input_video", "file_id": self.file_id}
            return {"type": "input_video", "video_url": self.url or self._data_url()}
        if k in ("pdf", "file"):
            if self.file_id:
                return {"type": "input_file", "file_id": self.file_id}
            if self.url:
                return {"type": "input_file", "file_url": self.url}
            return {"type": "input_file", "filename": self.filename or "document.pdf", "file_data": self._data_url()}
        raise ValueError(f"unknown part kind {k}")

    def describe(self) -> dict:
        """What the trace records instead of the bytes."""
        if self.kind == "text":
            return {"type": "text", "chars": len(self.text or "")}
        d = {"type": self.kind}
        if self.file_id:
            d["file_id"] = self.file_id
        if self.url:
            d["url"] = self.url
        d.update({k: v for k, v in self.meta.items() if k in ("bytes", "sha256", "mime", "name", "duration_s", "pages",
                                                                  "width", "height")})
        return d


# ---- constructors ------------------------------------------------------
def _load(path: str | Path) -> tuple[bytes, dict]:
    p = Path(path)
    raw = p.read_bytes()
    if len(raw) > INLINE_LIMIT:
        raise ValueError(f"{p.name}: {len(raw)} bytes > 50 MB inline limit; upload it and use file_id")
    # "path" is used locally for the cost estimate (ffprobe); describe() never puts it in the trace
    return raw, {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()[:16], "name": p.name,
                 "path": str(p.resolve())}


def pdf_page_count(raw: bytes) -> int | None:
    """Page count from the PDF bytes (/Type /Page objects); None if it cannot be read."""
    n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", raw))
    return n or None


def image_size(raw: bytes) -> tuple[int, int] | None:
    """(width, height) read from PNG / JPEG / GIF / WebP headers, stdlib only; None if unknown."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        return int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    if raw[:6] in (b"GIF87a", b"GIF89a") and len(raw) >= 10:
        return int.from_bytes(raw[6:8], "little"), int.from_bytes(raw[8:10], "little")
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" and len(raw) >= 30:
        fmt = raw[12:16]
        if fmt == b"VP8X":
            return 1 + int.from_bytes(raw[24:27], "little"), 1 + int.from_bytes(raw[27:30], "little")
        if fmt == b"VP8 ":
            return int.from_bytes(raw[26:28], "little") & 0x3FFF, int.from_bytes(raw[28:30], "little") & 0x3FFF
        if fmt == b"VP8L":
            b = int.from_bytes(raw[21:25], "little")
            return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
        return None
    if raw[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(raw):
            if raw[i] != 0xFF:
                return None
            marker = raw[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = int.from_bytes(raw[i + 2:i + 4], "big")
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                return int.from_bytes(raw[i + 7:i + 9], "big"), int.from_bytes(raw[i + 5:i + 7], "big")
            i += 2 + seg
    return None


def text(s: str) -> Part:
    return Part("text", text=s)


def image(path: str | Path | None = None, *, url: str | None = None, file_id: str | None = None) -> Part:
    if file_id or url:
        return Part("image", url=url, file_id=file_id)
    raw, meta = _load(path)
    mime = mimetypes.guess_type(str(path))[0] or "image/jpeg"
    size = image_size(raw)
    if size:
        meta["width"], meta["height"] = size
    return Part("image", data_b64=base64.b64encode(raw).decode(), mime=mime, meta={**meta, "mime": mime})


def audio(path: str | Path | None = None, *, file_id: str | None = None, url: str | None = None,
          duration_s: float | None = None) -> Part:
    """duration_s is required for file_id/url audio (the cost estimate needs it)."""
    if file_id or url:
        return Part("audio", file_id=file_id, url=url, meta={"duration_s": duration_s} if duration_s else {})
    ext = Path(path).suffix.lower()
    if ext not in _AUDIO_FMT:
        raise ValueError(f"audio must be .wav or .mp3 (got {ext}); convert with ember_core.media")
    raw, meta = _load(path)
    mime = "audio/wav" if ext == ".wav" else "audio/mpeg"
    if duration_s:
        meta["duration_s"] = duration_s
    return Part("audio", data_b64=base64.b64encode(raw).decode(), mime=mime, audio_format=_AUDIO_FMT[ext],
                meta={**meta, "mime": mime})


def video(path: str | Path | None = None, *, url: str | None = None, file_id: str | None = None,
          fps: float | None = None, duration_s: float | None = None) -> Part:
    """duration_s is required for file_id/url video (the cost estimate needs it)."""
    if file_id or url:
        meta = {k: v for k, v in (("fps", fps), ("duration_s", duration_s)) if v}
        return Part("video", url=url, file_id=file_id, meta=meta)
    if Path(path).suffix.lower() != ".mp4":
        raise ValueError("video must be .mp4")
    raw, meta = _load(path)
    if fps:
        meta["fps"] = fps
    if duration_s:
        meta["duration_s"] = duration_s
    return Part("video", data_b64=base64.b64encode(raw).decode(), mime="video/mp4", meta={**meta, "mime": "video/mp4"})


def pdf(path: str | Path | None = None, *, url: str | None = None, file_id: str | None = None,
        pages: int | None = None) -> Part:
    """pages: page count for file_id/url PDFs (otherwise the estimate assumes the 100-page maximum)."""
    if file_id or url:
        return Part("pdf", url=url, file_id=file_id, meta={"pages": pages} if pages else {})
    raw, meta = _load(path)
    meta["pages"] = pages or pdf_page_count(raw)
    return Part("pdf", data_b64=base64.b64encode(raw).decode(), mime="application/pdf",
                filename=Path(path).name, meta={**meta, "mime": "application/pdf"})


def coerce(item) -> Part:
    if isinstance(item, Part):
        return item
    if isinstance(item, str):
        return text(item)
    raise TypeError(f"expected Part or str, got {type(item).__name__}")
