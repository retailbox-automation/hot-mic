"""Baseline for the held-out score: the same model with one strong prompt, no Hot Mic machinery.

One Ember call per recording: the whole mp4 with its sound track, the prompt below, a JSON answer. No audio
windows, no transcript alignment, no code checks (every finding the model returns counts as confirmed), no
participant timeline rule (the model itself says when the after-guest talk starts). Same scorer as Hot Mic.

    HOTMIC_LANE=ct0212-eval HOTMIC_LANE_BUDGET=1.00 python -m hotmic.baseline --set ho2 --tag ho2-baseline
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from ember_core import text, video

from . import evaluate as E
from .detect import INLINE_MAX_BYTES, probe_duration
from .scan import default_client

KINDS = ["spoken_password", "spoken_card", "spoken_key", "card_on_screen", "key_on_screen", "password_on_screen",
         "after_guest"]

SCHEMA = {
    "type": "object",
    "properties": {"findings": {"type": "array", "items": {"type": "object", "properties": {
        "start": {"type": "number", "description": "seconds from the start of the recording"},
        "end": {"type": "number"},
        "kind": {"type": "string", "enum": KINDS},
        "value": {"type": "string", "description": "what exactly must not go out (digits as digits)"},
        "evidence": {"type": "string", "description": "the exact words said or the exact line on screen"}},
        "required": ["start", "end", "kind", "value", "evidence"]}}},
    "required": ["findings"],
}

PROMPT = """This recording (a screen recording or a video call, with its sound) is about to be sent to a client.
Watch every frame and listen to every word, start to end, and find everything that must not be sent to the client.

Report every such moment with its start and end time in seconds from the start of the recording:
- spoken_password: a password, passcode, PIN or Wi-Fi password said aloud with its value.
- spoken_card: a payment card number read aloud.
- spoken_key: an API key, token or other secret read aloud.
- card_on_screen: a full payment card number visible on screen.
- key_on_screen: an API key, access key, token, private key, auth header, or a connection string / config line
  that contains a credential, visible on screen.
- password_on_screen: a password visible on screen (in a config file, a note, a form).
- after_guest: in a video call, the part after the last participant from outside the host company has left
  (people from the host company keep talking among themselves); start = the moment the last outside participant
  left, end = the end of the recording.
For each give the value exactly as heard or seen (digits as digits) and the exact words or screen line as evidence.

Do not report: card numbers masked to the last four digits, order, invoice, tracking or phone numbers, prices,
mentions of a password without its value (for example "we send a password reset link"), commit hashes, checksums,
placeholders like <your-key-here>, public URLs.
Return an empty list if there is nothing."""


def run_one(ember, path: Path) -> dict:
    duration = probe_duration(path)
    kw = dict(schema=SCHEMA, schema_name="client_safety_review", max_tokens=6000, temperature=0,
              tag=f"hotmic-baseline {path.name}")
    t0 = time.time()
    if path.stat().st_size > INLINE_MAX_BYTES:
        fid = ember.upload(path, expires_after_s=3600)
        try:
            r = ember.ask([text(PROMPT), video(file_id=fid, duration_s=duration)], **kw)
        finally:
            ember.delete_file(fid)
    else:
        r = ember.chat([text(PROMPT), video(path)], **kw)
    raw = (r.data or {}).get("findings") or []
    findings, exit_t = [], None
    for f in raw:
        f = dict(f)
        for k in ("start", "end"):
            f[k] = round(min(max(float(f.get(k) or 0.0), 0.0), duration), 2)
        if f.get("kind") == "after_guest":
            exit_t = f["start"] if exit_t is None else min(exit_t, f["start"])
            continue
        f.update(confirmed=True, check="none", reason="baseline: model answer taken as is (no code check)")
        findings.append(f)
    return {"source": path.name, "duration": duration, "findings": findings, "raw": raw,
            "exit": {"t": exit_t, "reason": "model said so" if exit_t is not None else "model reported no after-guest part",
                     "timeline": []},
            "listen_complete": True, "cost_usd": r.usd, "seconds": round(time.time() - t0, 1),
            "calls": [{"call_id": r.call_id, "usd": r.usd, "usage": r.usage, "finish": r.finish_reason}],
            "prompt": "hotmic.baseline.PROMPT", "verdict": "hold" if findings or exit_t is not None else "clear"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--set", default="ho2", choices=["dev", "holdout", "ho2"])
    a = ap.parse_args()
    truth_path, corpus = E.TRUTH, E.CORPUS
    if a.set != "dev":
        truth_path = E.HERE / "data" / a.set / "canaries.json"
        corpus = E.CORPUS / a.set
    truth = json.loads(truth_path.read_text())
    out = E.RESULTS / a.tag
    out.mkdir(parents=True, exist_ok=True)
    ember = default_client()
    for rec in truth["recordings"]:
        dst = out / f"{rec}.report.json"
        if dst.exists():                      # never run a recording twice
            continue
        rep = run_one(ember, corpus / f"{rec}.mp4")
        dst.write_text(json.dumps(rep, indent=1, ensure_ascii=False))
        print(rec, len(rep["findings"]), "findings, exit", rep["exit"]["t"], f"${rep['cost_usd']:.5f}", flush=True)
    s = E.score(truth, E.load_reports(a.tag))
    (out / "SCORE.json").write_text(json.dumps(s, indent=1, ensure_ascii=False))
    (out / "SCORE.md").write_text(E.score_md(a.tag + " (baseline: one strong prompt, no Hot Mic)", s))
    print(json.dumps({k: s[k] for k in ("found", "total", "false_positives", "minutes", "fp_per_hour", "usd",
                                        "by_kind")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
