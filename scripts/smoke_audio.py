#!/usr/bin/env python3
"""Live smoke: one audio transcription through ember_core, compared with a reference text.

    python3 scripts/smoke_audio.py AUDIO.wav REFERENCE.txt [--lane core] [--budget 0.30]

Prints character similarity, usage, $ from the response, and the ledger re-count for the lane.
Use synthetic or your own recordings only.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from ember_core import EmberClient, audio  # noqa: E402
from scripts.recount import default_dirs, recount  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("audio")
ap.add_argument("reference")
ap.add_argument("--lane", default="core")
ap.add_argument("--budget", default="0.30")
a = ap.parse_args()

c = EmberClient(a.lane, a.budget, prompt_cache_key="ember-core-smoke")
counted = c.count_input_tokens(["Transcribe.", audio(a.audio)])
r = c.chat(["Transcribe this audio verbatim in its original languages (it may mix Russian and English). "
            "Return only the transcript.", audio(a.audio)], max_tokens=2000, tag="smoke-audio")
ref = Path(a.reference).read_text().strip()
sim = difflib.SequenceMatcher(None, ref.lower(), (r.text or "").strip().lower()).ratio()
print("free count input_tokens:", counted)
print("usage:", json.dumps(r.usage))
print(f"usd (from response usage): {r.usd:.9f}   finish: {r.finish_reason}   latency: {r.latency_ms} ms")
print(f"char similarity vs reference: {sim:.3f}")
print("HYP:", r.text)
rc = recount(default_dirs())
lane = rc["lanes"].get(a.lane)
print(f"recount lane '{a.lane}': ${lane['confirmed']:.9f} over {lane['calls']} calls; project confirmed ${rc['confirmed']:.9f}")
print("spend totals:", c.spend())
