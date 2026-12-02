# ember_core

A small, guarded Python client for **Meta Muse Ember** (`muse-ember-1.0`) on the Meta Model API.
Every call is priced, logged and checked against a hard spend limit before it is sent.

- Chat Completions and Responses API: text, images, audio (wav/mp3), video (mp4), PDF — inline base64, URL or Files API `file_id`.
- Structured output (JSON Schema), `reasoning_effort` (default `minimal`), `prompt_cache_key`.
- Retries with exponential backoff and jitter on 429/500/502/503, honouring `Retry-After`; 504 is not retried (per the API docs).
- **Spend ledger:** one JSON line per call with the full `usage` object and its $ cost.
- **Hard stop:** before each call the worst-case cost is reserved against the ledger of *all* lanes; the call is refused if it could push the project over **$8.00** or the lane over its own budget.
- `scripts/recount.py` re-computes the total from raw `usage` with the published prices, so anyone can check the spend.

Python 3.10+, standard library only (pytest for tests).

## Use

```python
from ember_core import EmberClient, audio, image, pdf, video

ember = EmberClient(lane="m96", lane_budget_usd="1.50", prompt_cache_key="m96-extract")

r = ember.chat(["Transcribe this call. Return only the transcript.", audio("call.wav")], max_tokens=4000)
print(r.text, r.usage, r.usd)

schema = {"type": "object", "properties": {"label": {"type": "string"}}, "required": ["label"]}
r = ember.chat(["Classify: 'I was charged twice'"], system="You label support tickets.", schema=schema)
print(r.data)          # {'label': 'billing'}

fid = ember.upload("screen.mp4")              # Files API, no token cost
r = ember.ask([video(file_id=fid), "List every action the user takes."])   # ask() picks Responses for file_id
```

Notes from our probes (2026-11-29):
- `reasoning_effort` defaults to `"max"` on Ember; with a small `max_tokens` the reasoning can use the whole output budget and return no text. The client defaults to `"minimal"` (`"none"` is rejected).
- The free `/v1/responses/input_tokens` count does not count media at all: a 34 s audio clip, a 60 s and a 143 s video all counted 166–215 tokens, while the 60 s video was billed 15,892 prompt tokens. So the pre-call estimate sizes media itself: audio 9 tokens/s and video 265 tokens/s from the clip duration (local `ffprobe`, header read only), images by 28-px tiles from the pixel size in the file header (a 1920×1080 frame was billed 2,691 + 72 prompt tokens, a 1280×720 one 1,196 + 72; 3,000 if the size is unknown) and 2,200 per PDF page (not yet measured), each ×1.5, plus the server count of the text part ×1.2. Remote media (`file_id` / URL) needs `duration_s=` (audio/video) or `pages=` (PDF; otherwise 100 pages are assumed). If a clip cannot be sized (no ffprobe, no duration) the call is refused with `EmberEstimateError` — never a zero estimate. The reservation always includes the full `max_tokens` output budget.

### API key

1. `META_MODEL_API_KEY` in the environment (for example under `infisical run -- …`), or
2. Infisical vault via Universal Auth, configured by `EMBER_VAULT_*` env vars or an untracked `.ember-vault.json` one level above the repo. The key is never printed or written to the logs.

### Where the logs go

By default one level above the repo (outside any worktree), shared by all lanes:

| Path | What |
|---|---|
| `spend/<lane>.jsonl` | one line per call: `ts` (UTC), `lane`, `model`, `endpoint`, `status`, full `usage`, `usd`, `billed` (`yes` / `no` / `unknown`), the pre-call estimate, `request_id`, optional `tag` |
| `trace/<lane>.jsonl` | the same line plus a redacted description of the prompt (text up to 400 chars, media as name/size/sha256 — never the bytes) and the output length/hash; `trace_content="full"` adds a redacted output excerpt |
| `spend/.pending/` | reservations of calls in flight |

`billed` semantics: `yes` — a 200 with usage; `no` — rejected before inference (4xx, 429, 502, 503), $0; `unknown` — a 500/504 or a lost connection, logged at the worst-case estimate so that the hard stop stays safe. `recount.py` reports confirmed spend and the upper bound separately.

### Re-count the spend

```bash
python3 scripts/recount.py                    # ../spend by default, or ./trace in the published repo
python3 scripts/recount.py trace --usage-usd 0.42   # compare with the Meta Usage page total, to the cent
```

It prints per-lane tokens and $, the recounted total, the sum of logged values and any mismatching line; exit code 1 on a mismatch.

### Media preparation

`ember_core.media` builds ffmpeg commands — cut a clip (`cut_cmd`, `cut_around_cmd`), extract audio from mp4 (`extract_audio_cmd`), lower bitrate/height/fps (`lower_bitrate_cmd`), silence intervals (`mute_cmd`), blur a rectangle (`blur_cmd`).

`media.run(argv, lane=...)` runs one on the Mac mini job queue (`heavy=True`, default):

1. `ssh mini mkdir -p <remote_dir>/in <remote_dir>/out`; `remote_dir` defaults to `~/lanes/2026-11-29-ember-<lane>` and must be a plain-named direct child of `~/lanes/`;
2. `rsync -a` of the command's own input files (each `-i`) into `in/` — paths that look like logs, keys or git data are refused;
3. `mini-heavy <project> --lane <lane> --timeout … --cwd <remote_dir> --no-sync-wait -- ffmpeg … in/… out/…`;
4. `rsync -a` of the output back to `local_out_dir` (or next to the output path you gave).

`media.cleanup_remote(lane=...)` deletes that folder on the mini (only `~/lanes/2026-11-29-ember-*`). `media.plan_remote()` returns the exact command list without running anything. `heavy=False` runs locally (tiny jobs only).

### Listening in windows (`ember_core.listen`)

Ember's timestamps for speech drift by tens of seconds on a long clip (a PIN said at 158 s came back at 111–127 s), but inside a 10 s window they are right to a second or two. `listen()` slices a 16-bit mono wav into overlapping windows (10 s, hop 7 s; pure Python), skips silent ones (RMS < 0.004), sends the rest in parallel through the client's budget stop, and returns findings with absolute time = window offset + time inside the window, merged across overlapping windows.

```python
from ember_core import EmberClient, listen as L
ember = EmberClient(lane="hotmic", lane_budget_usd="1.00")
res = L.listen(ember, "rec.wav", "work/rec", schema=SCHEMA, instructions=INSTRUCTIONS, workers=4)
res["findings"]   # [{"kind", "value", "evidence", "start", "end", "windows", ...}]
res["complete"]   # False if any window was refused by the budget or failed (see res["failed"])
```

The schema should return `findings[].t` in seconds from the start of the clip (or pass your own `parse`). Make the wav on the mini: `media.run([... "-i", "rec.mp4", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "rec.wav"], lane=...)`.

## Tests

```bash
python3 -m pytest -q          # offline, fake transport
python3 scripts/smoke_audio.py AUDIO.wav REFERENCE.txt   # one live call
```

## Pricing used

`muse-ember-1.0`, per 1M tokens (https://dev.meta.ai/docs/pricing-rate-limits, read 2026-11-29): input $0.10, cached input $0.004, output $0.50 (reasoning tokens count as output). Requests over 200K input tokens are billed at $0.30 / $0.012 / $1.50 in full.

## License

MIT
