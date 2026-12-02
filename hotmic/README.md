# hotmic — module reference

What Hot Mic is, the measured numbers, the proof files and the known limits are in the **README at the root of
the repository**; this page only maps the code.

## Commands

```bash
python -m hotmic serve --demo                          # replay of a recorded run: no key, no model calls → http://127.0.0.1:8765/
python -m hotmic export --demo site/                   # the same screen as a static folder (open site/index.html)
export META_MODEL_API_KEY=...                          # then, with ffmpeg installed:
python -m hotmic check meeting.mp4 --out run/          # findings → clean copy → re-check → report.json, report.html
python -m hotmic serve run/                            # the screen for that result; Send writes to run/outbox/
python -m hotmic recap run/meeting.clean.mp4 --report run/report.json   # client recap from the clean copy (or check --recap)
python -m hotmic.evaluate run --tag v10 && python -m hotmic.evaluate run --set holdout --tag ho1-v10
python -m hotmic.tools.maskall --tag v10               # mask + re-check every held recording of a run
python -m hotmic.tools.recheck_count --tags v10 ho1-v10 --write hotmic/README.md   # the count below, from the results
pytest                                                 # offline tests
```

## Agents (MCP)

An agent gets the transcript and the notes of a meeting only after Hot Mic checked it and re-checked the clean copy.
The server reads a folder of check folders (each holds `report.json`, and `transcript.json` / `notes.json` when they exist).

```bash
python -m hotmic mcp --root run/                                  # MCP server on stdio
python -m hotmic agent get_notes --root run/ --meeting <folder>   # the same tools as JSON on stdout (no MCP client needed)
```

Any MCP client that starts a stdio server takes this configuration (use the absolute path of the repository and of `run/`):

```json
{"mcpServers": {"hotmic": {"command": "python3", "args": ["-m", "hotmic", "mcp", "--root", "/abs/path/to/run"],
                           "cwd": "/abs/path/to/repository"}}}
```

| Tool | Returns |
|---|---|
| `list_meetings` | id, duration, time of the check, gate `open` / `held` |
| `get_check_status(meeting)` | gate state with the reason, and the held moments: kind, time, action (muted / blurred / cut), never a value |
| `get_transcript(meeting)` | segments of the clean copy: start, end, speaker, text; withheld parts as time and reason |
| `get_notes(meeting)` | recap and decisions of the clean copy |
| `get_action_items(meeting)` | owner, task, due |

The gate: `recap.ready(report)` has to be clean (a clean copy exists and its re-check is clean), the file has to come from the clean copy
and carry `check.passed = true`. Otherwise the answer is `{"status": "held" | "not_ready", "reason": ...}` and no content. The text that
passes is screened once more with the recap rules (finding values, Luhn, password with a value, key formats, words heard only in muted talk);
a hit holds the whole answer. Answers are built from a white list of fields: the rough text of the original, the values of findings,
the name of the source recording and the re-check log are never read.

## Files

| Path | What it does |
|---|---|
| `detect.py` | Ember watches video chunks (picture + sound): participants, on-screen findings with time and box |
| `listen.py` | Ember listens to the audio track in short windows; time of speech = window offset |
| `verify.py` | code decides: Luhn + card network, key formats, password word + value, the last-external-participant exit rule |
| `mask.py` | one ffmpeg command: mute, blur, cut the tail; a blur grows 15 % of the text height up and 60 % down, a card blur covers the whole payment form, and one-line text boxes also cover the line below: the model often boxes the label, not the value |
| `recap.py` | the client recap: one Ember call on the clean copy (only after a clean re-check), 4–6 lines; withheld by code if it holds a finding value, a Luhn-valid number, a password/PIN value or a key format (`verify.py` rules) |
| `agent.py` | the agent entrance: MCP server (stdio) and `agent` CLI, one gate, white-listed output |
| `scan.py` | the whole pass on one recording, and the re-check loop on the clean copy (`mask_and_check`) |
| `chunker.py` | cuts a long recording into overlapping chunks in one ffmpeg job |
| `app/` | the screen (`page.py`), real before/after frames (`frames.py`), `check` (`check.py`), local server and static export (`server.py`) |
| `evaluate.py` | scores a run against `data/canaries.json` (dev) or `data/holdout/canaries.json` (held-out) |
| `corpus/` | builds the synthetic corpus (macOS `say` + Pillow + ffmpeg) |
| `tools/` | `maskall` (mask + re-check a whole run), `recheck_count` (how often the re-check widened the mask), `proof` (before/after frames and muted-span levels), `frames`, `sheets` |
| `probe/` | platform probe: what one minute of mp4 really costs in tokens (`video_cost.py`) |
| `data/` | ground truth: synthetic canaries and hard negatives (`CANARIES.md`) |
| `results/`, `proof/` | evaluation runs and proof files referenced from the root README |
| `demo/` | the demo folder ships the full check report of a staged meeting; every secret in it is invented |

## Re-check on real runs

<!-- recheck-count:start -->
On real runs the re-check widened the mask in 1 of 8 held recordings (`v10b-e756acb` and `ho1-v10b-e756acb`; 8 of 8 clean after the re-check; counted by `python -m hotmic.tools.recheck_count` from `results/<tag>/<rec>.mask.json`).
<!-- recheck-count:end -->

## What Hot Mic leaves alone

Numeric hard negatives in the three sets: 12. Flagged as secrets: 0 of 12 (`v10-38cbe33`, `ho1-v10-38cbe33`, `ho2-3b75bb7`: 0 false findings).

- dev (5): pbp "Visa ending 4242"; awx masked account ••••6132, sort codes, invoice amounts; mtgA order number 4716 0093 2210 5587
- ho1 (3): mtgD phone number read aloud, "Account ending •••• 2210"; awxH masked accounts and amounts
- ho2 (4): mtgE phone number read aloud, 40-character commit hash; mtgF order numbers 5412 …, "Visa •••• 3155"

<!-- collateral:start -->
Measured on `v10b-e756acb` / `ho1-v10b-e756acb` and the demo runs, no Ember: tesseract OCR of the original and the clean copy at three moments of every blur, stt-local on every muted span (`results/v10b-e756acb/COLLATERAL.md`).

| | count |
|---|---|
| neighbour text lines hidden by a blur | 38 of 877 (pbp 9, nc1 13, oah 10, awxH 3, mtgC 2, mtgA 1, mtgB 0, mtgD 0, demo 0) |
| pbp, by cause | 2 right of the key (the key blur reaches the panel on the right), 1 inside the model's own key box, 6 under the card blur at 61–69 s (the tools caption under the payment form) |
| numeric hard negatives on screen during a blur, hidden | 2 of 5 (mtgD, both in the 1-s time pad before the key screen; the screen is open 13.0–24.0 s) |
| words muted that are not the secret | 179 (+10 in the stress demo, shifted on purpose) |
| phone numbers inside a muted span | 0 |
| words hidden only during the 1-s time pad | 241 |
| letters cut at the blur edge, still readable | 10 |
<!-- collateral:end -->

Every Ember call goes through `ember_core` (spend ledger, hard stop, trace).
