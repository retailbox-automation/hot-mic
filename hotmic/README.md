# Hot Mic — a recording does not leave the team until it has been watched and heard in full

Meeting bots and screen recorders send recordings to people outside the team: recaps to clients, demo videos,
bug reports. The recording keeps running after the guest leaves. Someone reads a password aloud. A card number
sits on screen for five seconds. Nobody re-watches an hour of video before pressing send.

Hot Mic does. Before a recording goes out, **Muse Ember watches every frame and listens to every word of the
mp4, minute by minute**, and returns each moment where a secret is exposed — with a timestamp, the value, the
quote, and where it is on screen. **Code then decides**, not the model: card numbers must pass Luhn and match
a card network, keys must match a known format, a password must have a real value next to a password word,
and "after the guest left" comes from the participant timeline. Confirmed moments are muted, blurred, or cut
by ffmpeg, and a clean copy goes out with a short report.

> Status: prototype for the Meta Muse Ember Hackathon (Nov 23 – Dec 2, 2026). All numbers below are measured
> on the corpus in `data/` — see *Proof*.

## Proof

| Claim | Number | How to check |
|---|---|---|
| **Held-out set** (12 new canaries, ground truth committed before the run, commit b3b006e) | **9 of 12, 0 false positives** | `results/ho1-c77c67d/SCORE.md` — misses: a hex API key, a config-file password reported as a key, a card number read across two audio windows |
| Dev set, current code (v9) | **20 of 20** | `results/v9/SCORE.md` |
| Held-out set after the fixes it revealed (v9 — no longer held-out) | **12 of 12** | `results/ho1-v9/SCORE.md` |
| First dev run, before any fixes | **19 of 20** | `results/v4/SCORE.md` (miss: a password split across two audio windows) |
| False positives (confirmed by code, no canary) | **0 in 21.9 min** (dev + held-out), incl. 2 clean recordings and 10 hard negatives | `results/v9`, `results/ho1-v9` → `fp` |
| Input tokens per minute of mp4 (video + sound) | **≈ 15,900** (60.1 s clip: 15,892 billed) | `probe/video_cost.py`, `spend/hotmic.jsonl` |
| Cost to review one minute, first time | **$0.0029** (17 min, 169 calls, 338,782 in / 32,098 out tokens, $0.0495) | `results/v4` |
| Cost to review the same minute again | **$0.0012** (92 % of input served from the prompt cache) | `results/v6` |
| Clean copy made and checked | 2 recordings: card, expiry, CVC and keys blurred; passwords muted (level 0.13 → 0.000 inside the span); tail after the guest left cut (80.0 s → 54.0 s) | `proof/*-before.jpg`, `proof/*-after.jpg`, `proof/*-proof.json` |
| Ember re-checks its own redaction | after masking it hears no password and reads no card or key on the clean copy; the same check on the original reads all of them | `proof/*-mask-check.json`, `proof/relook-control-original.json` |
| Tests | **54** Hot Mic tests (95 with the shared client), no network | `pytest tests/` |

All 32 canaries are synthetic. The honest number for unseen data is the held-out **9 of 12**: everything after it
was fixed by looking at those misses. Each fix is generic (window boundaries, hex keys, config files) and has a test.

## How it works

```
recording.mp4 ─┬─► 60-s video chunks ──► Ember (picture + sound, JSON schema)
               │        participants: present / left, org from the call tiles
               │        screen findings: start, end, kind, value, quote, box   ← frame times are exact
               └─► audio track ─► 10-s windows, 7-s hop (pure Python) ──► Ember (sound only, ~$0.00015/window)
                        spoken findings: value + quote; time = window offset  ← speech times from the model drift
                   ▼
              verify.py (code decides)
                   cards: digits → Luhn → network prefix; "Visa ending 4242" never passes
                   keys: AWS, private-key block, JWT, Google, GitHub, Stripe, Slack, URL with a password,
                         or high entropy next to a key word (receipt signatures and hashes rejected)
                   passwords: a value right after password / PIN / passcode (context from the neighbouring
                         window), not "we email a password reset link"
                   exit rule: cut from the moment the LAST external participant leaves (a repeated
                         "left" keeps the first time; one guest leaving while another stays is not an exit)
                   ▼
              mask.py → one ffmpeg command: mute 3 s before / 1 s after, blur the box ±1 s
                        (card box reaches the expiry/CVC row, key box the rest of the line), cut the tail
                   ▼
              re-check: Ember listens to every muted span and looks at every blurred frame of the CLEAN copy;
                        any part of a secret still there → widen and redo (up to 3 rounds), else HOLD for a human
                   ▼
              clean.mp4 + report.md  (verdict HOLD / CLEAR, what was removed, cost)
```

## Corpus (`data/CANARIES.md`)

20 **synthetic** canaries planted into 5 recordings — three of our own published hackathon demo videos and two
staged internal meetings voiced by TTS — plus two clean recordings that only count false positives.
Canaries: passwords and a PIN read aloud over the narration, a card number read aloud, network test card
numbers on screen, the AWS documentation example key, a private-key block, a JWT, an env line with a database
password, a Google-style key, and two "the guest left, the team kept talking" tails. Hard negatives: a sandbox
"Visa ending 4242", receipt signatures in logs, masked account numbers, a 16-digit order number that fails Luhn,
one guest leaving while another stays, and "we email a password reset link".

No client data and no real people's voices other than our own narration. No real secrets anywhere.

## Platform findings (Muse Ember)

1. **The free `/v1/responses/input_tokens` count does not price media.** For a 60.1 s mp4 it returned 215
   tokens; the real request billed 15,892 (≈ ×74). For a 143 s mp4 it returned 166 — the same as for a 34 s wav.
   A budget guard that trusts the free count reserves almost nothing for video. Our client sizes media by
   duration instead (≈265 tokens per second of video, ≈9 per second of audio, ×1.5 margin).
2. **Frame times are exact, speech times drift.** On-screen events came back to the second (card 62–68 s,
   key 125–131 s, exactly as planted). A PIN said at 158 s came back at 111 s (whole mp4), 127.5 s (60-s chunk)
   and 113 s (audio track alone); transcript times went out of order. So time for speech is set by code:
   short audio windows whose offsets we know.
3. **The prompt cache works on video.** Re-reviewing the same chunks served 310,339 of 338,782 input tokens
   from the cache ($0.004 instead of $0.10 per 1M) — a re-review after an edit costs ~40 % of the first one.
4. **mp4 with sound is one input**, and `reasoning_effort: "minimal"` is needed for bulk work (with the default,
   reasoning can eat the whole output budget and return no content).

## Known limits

- Corpus is small (22 min) and every secret is planted; the held-out set has 12 canaries — a second, fresh
  held-out set is needed before quoting a recall above 9 of 12.
- A widened key blur can cover part of a neighbouring participant tile.
- Spoken passwords are confirmed by a password word plus a value; a password said with no such word is left to
  the model's candidate list (shown, not auto-muted).

## Run

```bash
python -m hotmic serve --demo                          # replay of a recorded run: no key, no model calls → http://127.0.0.1:8765/
python -m hotmic export --demo site/                   # the same screen as a static folder (open site/index.html)
export META_MODEL_API_KEY=...                          # then, with ffmpeg installed:
python -m hotmic check meeting.mp4 --out run/          # findings → clean copy → re-check → report.json, report.html
python -m hotmic serve run/                            # the screen for that result; Send writes to run/outbox/
python -m hotmic.evaluate run --tag v10 && python -m hotmic.evaluate run --set holdout --tag ho1-v10
python -m hotmic.tools.maskall --tag v10               # mask + re-check every held recording of a run
pytest                                                 # offline tests
```

Every Ember call goes through `ember_core` (spend ledger, hard stop, trace). Built during the hackathon window.
