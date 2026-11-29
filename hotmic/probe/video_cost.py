"""Probe: what one minute of mp4 (video + audio) costs on Muse Ember, and whether it hears speech and reads
on-screen text with timestamps. Usage: python -m hotmic.probe.video_cost <clip.mp4> <seconds> [fps]"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ember_core import EmberClient, text, video  # noqa: E402

clip, secs = Path(sys.argv[1]), float(sys.argv[2])
fps = float(sys.argv[3]) if len(sys.argv) > 3 else None
e = EmberClient(lane="hotmic", lane_budget_usd="0.80")
prompt = ("Watch and listen to this whole clip. Return JSON: {\"speech\": [{\"t\": seconds, \"said\": exact words}], "
          "\"screen\": [{\"t\": seconds, \"text\": main on-screen text}]}. One entry per sentence / per screen change.")
parts = [text(prompt), video(clip, fps=fps)]
counted = e.count_input_tokens(parts)
r = e.chat(parts, max_tokens=3000, schema={"type": "object"}, tag=f"probe-video-cost fps={fps}")
u = r.usage
pin = u.get("prompt_tokens")
print(json.dumps({"clip": clip.name, "seconds": secs, "fps": fps, "count_free": counted, "billed_prompt": pin,
                  "completion": u.get("completion_tokens"), "usage": u, "usd": r.usd,
                  "prompt_per_min": round(pin / secs * 60) if pin else None, "finish": r.finish_reason}, indent=1))
print(json.dumps(r.data, ensure_ascii=False, indent=1)[:4000])
