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
        d.update({k: v for k, v in self.meta.items() if k in ("bytes", "sha256", "mime", "name", "duration_s", "pages")})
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


def text(s: str) -> Part:
    return Part("text", text=s)


def image(path: str | Path | None = None, *, url: str | None = None, file_id: str | None = None) -> Part:
    if file_id or url:
        return Part("image", url=url, file_id=file_id)
    raw, meta = _load(path)
    mime = mimetypes.guess_type(str(path))[0] or "image/jpeg"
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
