"""Listening in short windows: speech events with timestamps that code can trust.

Platform finding (2026-11-29, Hot Mic probes): Ember's own timestamps for SPEECH drift on a long
clip by tens of seconds — a PIN said at 158 s came back at 111 s (whole mp4), 127.5 s (60 s chunk)
and 113 s (whole audio track) — while inside a 10 s window the position is right to a second or two.
So the audio track is sliced into short overlapping windows (pure Python, 16-bit mono wav), Ember
listens to each, and the absolute time = the window's own offset + the time inside it.

Make the wav once on the mini, e.g. with ember_core.media:
    media.run([... "-i", "rec.mp4", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "rec.wav"], lane=...)
Audio is ~9 tokens/s, so one 10 s window costs about $0.0001-0.0005 with a short JSON answer.
Silent windows are never sent. Every call goes through the client's shared budget stop.
"""
from __future__ import annotations

import math
import sys
import wave
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from .client import EmberClient, EmberError
from .ledger import BudgetExceeded
from .parts import audio, text

WIN_S = 10.0
HOP_S = 7.0              # 3 s overlap: a short phrase on a window edge is whole in the next window
SILENCE_RMS = 0.004      # RMS level (0..1) below which a window is not sent
FINDING_LEN_S = 4.0      # assumed length of a spoken item after its start, capped at the window end
MERGE_GAP_S = 4.0


def windows(duration: float, win: float = WIN_S, hop: float = HOP_S) -> list[tuple[float, float]]:
    """Overlapping [a, b) spans covering [0, duration]."""
    if win <= 0 or hop <= 0 or hop > win:
        raise ValueError("need 0 < hop <= win")
    out, a = [], 0.0
    while a < duration:
        b = min(a + win, duration)
        out.append((round(a, 3), round(b, 3)))
        if b >= duration:
            break
        a += hop
    return out


def read_pcm(path: str | Path) -> tuple[array, int]:
    """16-bit mono wav → (samples as array('h'), sample rate)."""
    with wave.open(str(path)) as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError(f"{Path(path).name}: need 16-bit mono wav (ffmpeg -ac 1 -c:a pcm_s16le)")
        pcm = array("h")
        pcm.frombytes(w.readframes(w.getnframes()))
        sr = w.getframerate()
    if sys.byteorder == "big":
        pcm.byteswap()
    return pcm, sr


def rms(seg: array) -> float:
    if not len(seg):
        return 0.0
    return math.sqrt(sum(s * s for s in seg) / len(seg)) / 32768.0


def _segment(pcm: array, sr: int, a: float, b: float) -> array:
    return pcm[int(a * sr):int(b * sr)]


def write_window(pcm: array, sr: int, a: float, b: float, path: str | Path) -> float:
    """Write [a, b) seconds to a 16-bit mono wav; returns its RMS level (0..1)."""
    seg = _segment(pcm, sr, a, b)
    out = array("h", seg)
    if sys.byteorder == "big":
        out.byteswap()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(out.tobytes())
    return rms(seg)


def merge(found: list[dict], gap: float = MERGE_GAP_S) -> list[dict]:
    """Same kind within `gap` s (overlapping windows) → one finding with the longest value."""
    out: list[dict] = []
    for f in sorted(found, key=lambda x: x["start"]):
        for g in out:
            if g.get("kind") == f.get("kind") and f["start"] <= g["end"] + gap:
                if len(str(f.get("value", ""))) > len(str(g.get("value", ""))):
                    g["value"], g["evidence"] = f.get("value", ""), f.get("evidence", "")
                g["start"], g["end"] = min(g["start"], f["start"]), max(g["end"], f["end"])
                g["windows"] = sorted(set(g.get("windows", []) + f.get("windows", [])))
                break
        else:
            out.append(dict(f))
    return out


def default_parse(data: dict, a: float, b: float, k: int) -> list[dict]:
    """data["findings"][i]["t"] = seconds inside the window → absolute start/end; other keys are kept."""
    out = []
    for f in (data or {}).get("findings") or []:
        t = min(max(float(f.get("t") or 0.0), 0.0), b - a)
        item = {key: v for key, v in f.items() if key != "t"}
        item.update({"start": round(a + t, 2), "end": round(min(b, a + t + FINDING_LEN_S), 2), "windows": [k],
                     "time_from": f"audio window {a:g}-{b:g}s", "t_in_window": round(t, 2)})
        out.append(item)
    return out


def listen(client: EmberClient, wav: str | Path, work_dir: str | Path, *, schema: dict, instructions: str,
           win: float = WIN_S, hop: float = HOP_S, workers: int = 4,
           parse: Callable[[dict, float, float, int], list[dict]] = default_parse,
           silence_rms: float = SILENCE_RMS, min_window_s: float = 1.0, max_tokens: int = 900,
           schema_name: str = "listen", tag: str = "listen", prompt_cache_key: str | None = None,
           merge_gap: float = MERGE_GAP_S, temperature: float | None = 0) -> dict:
    """Send every non-silent window of `wav` to Ember (in parallel) and merge the findings.

    Returns {"findings", "windows", "duration", "usd", "calls", "failed", "complete"}. A window refused by
    the budget stop or failing with an API error is listed in "failed" and "complete" is False — never
    silently dropped."""
    wav, work_dir = Path(wav), Path(work_dir)
    pcm, sr = read_pcm(wav)
    duration = len(pcm) / sr
    work_dir.mkdir(parents=True, exist_ok=True)
    spans = windows(duration, win, hop)

    def one(job):
        k, (a, b) = job
        level = rms(_segment(pcm, sr, a, b))
        base = {"k": k, "a": a, "b": b, "rms": round(level, 5)}
        if b - a < min_window_s:
            return {**base, "skipped": "too short"}
        if level < silence_rms:
            return {**base, "skipped": "silence"}
        p = work_dir / f"{wav.stem}_w{k:03d}_{a:g}-{b:g}.wav"
        write_window(pcm, sr, a, b, p)
        try:
            # duration_s is known exactly, so the cost estimate needs no ffprobe per window
            r = client.chat([text(instructions), audio(p, duration_s=b - a)], schema=schema,
                            schema_name=schema_name, max_tokens=max_tokens, temperature=temperature,
                            tag=f"{tag} {wav.stem}@{a:g}", prompt_cache_key=prompt_cache_key)
        except BudgetExceeded as e:
            return {**base, "failed": "budget", "error": str(e)}
        except EmberError as e:
            return {**base, "failed": type(e).__name__, "error": str(e)[:300]}
        d = r.data if isinstance(r.data, dict) else {}
        return {**base, "data": d, "findings": parse(d, a, b, k), "usd": r.usd, "call_id": r.call_id,
                "usage": r.usage}

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        res = sorted(ex.map(one, enumerate(spans)), key=lambda x: x["k"])
    found = [f for r in res for f in r.get("findings", [])]
    failed = [{"k": r["k"], "a": r["a"], "b": r["b"], "why": r["failed"]} for r in res if "failed" in r]
    return {"findings": merge(found, merge_gap), "windows": res, "duration": duration,
            "usd": sum(r.get("usd", 0.0) for r in res), "failed": failed, "complete": not failed,
            "calls": [{"call_id": r["call_id"], "usd": r["usd"], "usage": r["usage"], "chunk": f"audio@{r['a']}"}
                      for r in res if "call_id" in r]}


__all__ = ["windows", "read_pcm", "write_window", "rms", "merge", "default_parse", "listen",
           "WIN_S", "HOP_S", "SILENCE_RMS"]
