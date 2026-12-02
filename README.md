# Hot Mic

The meeting notetaker that checks itself before anything leaves.

Bring the recording from any recorder. Muse Ember watches and listens to the whole video, code verifies every finding, ffmpeg masks it, and Ember checks the clean copy again. Only after that re-check is clean does Hot Mic hand out the transcript and notes, written from the clean copy, to a person or an agent; until then the meeting shows as "held". A person approves sending. The model never sends.

Built Nov 23 – Dec 2 on Muse Ember, alone, for the Meta Muse Ember Hackathon.

## What it does

- **Safety check.** Finds what must not leave a recording: a card number or key on screen, a password said aloud, the talk after the last guest left. Masks it in a clean copy and has Ember check that copy again. This part is measured below.
- **Transcript.** Every line with its speaker and start and end time, written by Ember from the clean copy in one call (`transcript.json`, `python -m hotmic transcribe <name>.clean.mp4 --report report.json`). On six staged meetings: word error 1.6 % after normalizing numbers, case and punctuation, 13.5 % raw; speaker right 100 %.
- **Notes.** Summary, decisions and action items with owners, written by Ember from the clean copy in one call (`notes.json`, `python -m hotmic notes <name>.clean.mp4 --report report.json`).
- **Code checks both.** Before anything is shown, code holds back any line or field that contains a finding's value, a number that passes Luhn, a password with its value, a key format, or words heard only in the muted parts, and says why.
- **For agents.** An MCP server on stdio (`python -m hotmic mcp --root <folder>`) and the same five tools on the CLI (`python -m hotmic agent <tool> --root <folder> --meeting <id>`): `list_meetings`, `get_check_status`, `get_transcript`, `get_notes`, `get_action_items`. They return data only after a clean re-check; before that they answer "held" or "not_ready" with the reason and no content, and a second code check runs on the way out.
- **Meeting page.** The notes, the transcript, the held moments and a "Send clean version" button on one page.

## Proof first

Every number below comes from a file in this repository or a command you can run. All secrets in the test recordings are synthetic.

| Claim | Evidence (path or command) | What you will see |
|---|---|---|
| On a second held-out set, built on Dec 2 after the code was frozen, Hot Mic found **13 of 14** planted secrets (95 % interval 69–99 %) with **0 false positives** in 4.29 minutes | `hotmic/results/ho2-3b75bb7/SCORE.md`; the plan I wrote before the run: `hotmic/data/ho2/PREREG.md` | 13 ✅ and 1 ❌ (a card number read aloud: Ember wrote 18 digits, code rejected it) |
| The order is checkable in git: code frozen, then ground truth committed, then results | tags `freeze-ho2` → `ho2-truth` → `ho2-results`: `git log --tags --simplify-by-decoration --format='%d %cI'`; the first model call of that run is in `trace/eval-ho2-dec2.jsonl` | `ho2-truth` at 16:30:50Z, the first Ember call of the run at 16:32:12Z, `ho2-results` at 16:35:49Z |
| Same model, same recordings: one strong prompt over the whole recording found **12 of 14** with **2 false alarms at the wrong time**; Hot Mic found **13 of 14** with **0**. Both false alarms are real secrets placed 30–46 seconds away from where they were said, so a mask built on them would mute the wrong moment | `hotmic/results/ho2-baseline/SCORE.md`, `hotmic/baseline.py` (the prompt is in `hotmic/data/ho2/PREREG.md`) | a spoken password put at 8–13 s (said at 38–44 s) and a spoken card at 58–63 s (said at 104–112 s) |
| The first held-out set (Nov 29): **9 of 12**, **0 false positives**. On both held-out sets together: **22 of 26** (95 % interval 66–94 %) | `hotmic/results/ho1-c77c67d/SCORE.md` | 3 misses, each with the reason code gave for rejecting it |
| After I fixed what the ho1 misses showed: **20 of 20** on the dev set and **12 of 12** on ho1 (no longer held out) | `hotmic/results/v10-38cbe33/SCORE.md`, `hotmic/results/ho1-v10-38cbe33/SCORE.md` | `Found 20 of 20`, `Found 12 of 12` |
| No look-alike was flagged: 20 of them across the three sets, such as a sandbox "Visa ending 4242", 16-digit order numbers that fail Luhn, "we email a password reset link", a phone number read aloud, a guest who drops and rejoins (no cut there; the hosts' talk while that guest is away is muted, see How it works) | `false_positives` in `hotmic/results/v10-38cbe33/SCORE.json`, `ho1-v10-38cbe33/SCORE.json`, `ho2-3b75bb7/SCORE.json`; the look-alikes are listed in each set's `CANARIES.md` under `hotmic/data/` | `"false_positives": 0` in 16.99 + 4.93 + 4.29 minutes |
| Transcript on six staged meetings (906 script words, synthetic voices), one Ember call per recording, measured on the original recordings against the script: word error **1.6 %** after normalizing numbers, case and punctuation (95 % interval 0.7–2.7 %), **13.5 %** raw; words with the right speaker **100 %** (100–100 %); median start-time error **0.73 s** (0.61–0.80 s) | `hotmic/results/transcript-eval.md`, `python -m hotmic transcript-eval --approach whole --work <dir>` | the per-meeting table, marked NOT FOR DECISION because 906 words is a small sample |
| On 13 of my published hackathon demo videos, run as they are with nothing planted (30.9 minutes of real screens and speech), Hot Mic raised **0 false alarms** and let all 13 through, at **$0.0026 per minute** | `hotmic/results/real/SUMMARY.md` (per-video numbers and links) | 13 clear, 0 confirmed findings; the model raised one candidate, a truncated CI token prefix, and code rejected it |
| Reviewing a minute of recording costs **$0.0029** the first time and **$0.0012** the second time (prompt cache) | usage of every call in `hotmic/results/v4/*.report.json` and `hotmic/results/v6/*.report.json` | v4: 169 calls, 338,782 input and 32,098 output tokens, $0.0495 for 16.99 min. v6: the same 169 calls, 310,339 input tokens served from cache, $0.0200 |
| The whole project spent **$0.88** on Muse Ember, out of the $10 budget, and you can recount it from the trace | `python3 scripts/recount.py trace` | per-label tokens and $, recounted total = logged total, `per-line mismatches: 0`, `OK`, and a `tokens, all logs` line to compare with the Usage page |
| Proof of usage: a screenshot of the Usage page for Team 1771595844098393 (Nov 23 – Dec 2, filtered to Muse Ember). Its token and request totals match `recount.py`. Spend on that page shows $0.00 because every call ran on free credits | the screenshot and the last lines of `python3 scripts/recount.py trace` | page: 6.2M input, 902.3k output, cache hit rate 32.5 %, 3.3k requests; trace: 6,175,227 input, 902,327 output, 32.5 % cached, 3,321 billed calls |
| After masking, Ember watches and listens to the **clean** copy again and finds nothing; the same look at the original frames reads every card and key on them | `hotmic/proof/pbp-mask-check.json`, `hotmic/proof/mtgA-mask-check.json`, `hotmic/proof/relook-control-original.json` | clean copy: `"rounds": 1`, `"clean_of_secrets": true`, `"readable": []`. Original: the test card `4242 4242 4242 4242` and the AWS example key are read back |
| The mask works: test card number and key blurred, passwords muted, the talk after the guest left cut off | `hotmic/proof/*-before.jpg` / `*-after.jpg`, `hotmic/proof/pbp-proof.json`, `hotmic/proof/mtgA-proof.json` | loudness around the muted passwords 0.137 → 0.003; the meeting cut from 80.0 s to 54.0 s, when the last guest left |
| Four things I learned about the platform, each with a way to reproduce it | see [Platform findings](#platform-findings) | numbers and the command or file for each |

## Built during the hackathon

I wrote everything in this repository between Nov 23 and Dec 2, 2026, during the Muse Ember Hackathon. The first commit is dated Nov 28, 2026 (`git log --reverse | head`). There is no older code in here.

## Built before the hackathon (not part of this entry)

- **The meeting bot.** Hot Mic sits after any meeting bot. In my own work the recordings come from RetailBox Notetaker, a bot I built before this hackathon. Hot Mic did not run in that meeting. None of the bot's code is in this repository.
- **Background footage in the test recordings: my own earlier hackathon demo videos (footage only, no code).** Seven of the thirteen test recordings use six demo videos I made for earlier hackathons (Aug–Nov 2026) as background. I planted synthetic secrets into five of them (spoken passwords, test card numbers on screen, the AWS documentation example key); two are left clean to count false alarms. The other six recordings are staged meetings voiced by text-to-speech, with made-up people and companies.
- **The call screenshot in the video.** The call screenshot in shot 3 is a real screenshot from my own earlier meetings. In it the other participant's name label is replaced with a made-up name, the meeting title and an app pop-up are painted over, and the bot tile is blurred.
- **Related earlier work:** Context Firewall (NEAR hackathon, text only). It shares no code with Hot Mic.

## Judge it in 2 minutes

Requirements: Python 3.10 or newer (standard library only). The demo needs no key, makes no model calls and costs nothing.

```bash
git clone <this repo> && cd <repo>
python -m hotmic serve --demo        # replay of a recorded run → http://127.0.0.1:8765/
```

You will see the meeting page: the notes (held by the code check in the Normal tab, shown in the Stress tab), the transcript, and the held email for the recording: how many moments should not leave, each moment with its time and evidence, before and after frames, the re-check of the clean copy, and a "Send clean version" button. Sending only writes the email and the report to a local `outbox/` folder; no email goes anywhere. `python -m hotmic export --demo site/` writes the same screen as a static folder (open `site/index.html`).

The web demo is a replay because every live call would spend the hackathon's $10 budget. To see a live run, check your own recording with your own key. It calls Muse Ember for real, costs about $0.003 per minute of recording, and needs ffmpeg with ffprobe on your PATH:

```bash
export META_MODEL_API_KEY=...        # your Meta Model API key
python -m hotmic check meeting.mp4 --out run/    # findings → clean copy → re-check → report.json, report.html
python -m hotmic serve run/                      # the screen for that result; Send writes to run/outbox/
```

After a check, `python -m hotmic transcribe` and `python -m hotmic notes` write `transcript.json` and `notes.json` next to `report.json`; `python -m hotmic mcp --root <folder>` serves them to agents over stdio, and `python -m hotmic agent <tool> --root <folder> --meeting <id>` prints the same JSON.

Tests and the MCP server need a few packages beyond the standard library: `pip install numpy pillow "mcp<2" pytest`, then `python -m pytest -q` (316 tests). The MCP server is written for the mcp 1.x SDK; mcp 2.x renamed FastMCP and will not start it. The demo and `scripts/recount.py` need none of these.

`check --budget` sets a hard stop in dollars for the run (default 1.00). `--queue` (seen in my demo recording) is my own flag that sends ffmpeg work to a job queue on another machine; you don't need it: `python -m hotmic check` runs ffmpeg locally.

## Demo (replay, no model calls)

`python -m hotmic serve --demo` (or `python -m hotmic export --demo site/` and open `site/index.html`, no server) shows a recorded run of Hot Mic on the staged test meeting `mtgC` (57 seconds, listed in `hotmic/data/holdout/CANARIES.md`; the replayed runs are in `hotmic/demo/`). Every number on the page comes from those recorded runs. `hotmic/demo/mtgF/` is one more page of the same kind, for the staged meeting `mtgF` (64 seconds), whose notes passed the code check: it is the meeting behind the notes scene in the video. Each run folder has a `leak-check.txt`, the output of `python -m hotmic leak-check` against that run's original report: 0 leaks in all three; the one match it set aside ("oppe", a piece of a secret, inside the word "dropped") is listed there with the reason.

The page has two tabs:

- **Normal run** (the default tab). Default safety margin around spoken secrets: 3.0 s before and 1.0 s after (`SPOKEN_PAD_BEFORE` and `SPOKEN_PAD_AFTER` in `hotmic/mask.py`). The re-check of the clean copy was clean on round 1 (the check cost $0.0046, `total_usd` in `hotmic/demo/normal/report.json`; the transcript $0.0017 more, `usd` in `transcript.json`). The code check held the notes of this run (see [Limitations](#limitations)). The demo also mutes 00:20–00:26, the talk while the guest was away ("Muted 00:20–00:26: talk while the guest was away"). The model puts the guest's drop at 19.0 s and the return at 25.0 s, both earlier than in the audio, so the mute runs 19.75–25.75 s. Checked against mtgC's original audio, this away mute takes no one else's words, and the host's aside is muted in full.
- **Stress test** (`check --stress-shift 6`). The mute of every spoken secret is moved 6 s later on purpose, to mimic the timestamp drift I measured (see [Platform findings](#platform-findings)). In the recorded run the re-check heard what was left twice, widened the mute by 2.5 s and then by 5 s, and the third round was clean (the check cost $0.0040, the transcript $0.0015 more). The notes of this run passed the code check: 4 lines. The run records the shift in `report.json` under `stress_shift_s` (`hotmic/demo/stress/report.json`).

## How it works

The model never presses send. It reports what it saw and heard; code decides what counts; ffmpeg edits; the model checks the edit; a person sends.

```
recording.mp4
   │
   ├─► 60-second mp4 chunks (picture + sound in one input) ──► Muse Ember, JSON schema
   │        who is in the call and when they leave · secrets on screen with time and position
   │
   └─► audio track ──► 10-second windows, 7-second hop ──► Muse Ember, JSON schema
            what was said, and any password, PIN, card number or key said aloud
   ▼
verify.py: code decides, not the model
   cards: digits → Luhn check → card network prefix ("Visa ending 4242" never passes)
   keys: AWS, private key block, JWT, Google, GitHub, Stripe, Slack, URL with a password,
         or a high-entropy string next to a key word (receipt signatures and hashes rejected)
   passwords: a real value right after password / PIN / passcode ("we email a password reset link" rejected)
   exit: cut from the moment the LAST external participant leaves
   away: mute the hosts' talk while the only external guest is away and then rejoins
   ▼
mask.py: one ffmpeg command that mutes, blurs the box and cuts the tail
   ▼
re-check: Ember listens to every muted span and looks at the middle frame of every blur in the CLEAN copy;
          any part of a secret still there → widen the mask and redo (up to 3 rounds), else hold for a person
   ▼
transcript.json + notes.json: written by Ember from the CLEAN copy only;
   code holds back any line or field with a finding's value, a Luhn number, a password value,
   a key format or words heard only in the muted parts
   ▼
gate: nothing reaches a person or an agent until the clean copy's re-check is clean ("held" until then)
   ▼
meeting page · MCP server and CLI for agents · email with the clean copy → a person presses "Send clean version"
```

On the eight staged recordings that needed a clean copy (v10b, `hotmic/results/v10b-e756acb/MASK.md` and `hotmic/results/ho1-v10b-e756acb/MASK.md`), all eight clean copies passed the re-check, seven of them on round 1. In the eighth (mtgB) the re-check still heard the password, so it widened the mute twice, by 5 s on each side in the end, and the copy passed on round 3. The demo's stress test runs the same path on purpose: it shifts the mute 6 s to mimic the timestamp drift I measured, and the re-check caught the leftover twice and widened the mute by 2.5 s, then 5 s.

Transcript and notes. Once the clean copy passes the re-check, Ember transcribes it with speakers and times in one call on the whole recording and writes the notes from it in another. I tried 60-second pieces too; on two meetings they were worse (word error 13.8 % vs 3.1 %), and lines that started near the seam went missing. The listening text Hot Mic uses to find secrets comes from the original recording, so it is never shown, never put in the transcript and never given to an agent. On the three demo pages the transcript call cost $0.0004 to $0.0017 per meeting of about a minute (`usd` in each `hotmic/demo/*/transcript.json`).

Code: `hotmic/detect.py` (video chunks), `hotmic/listen.py` (audio windows), `hotmic/verify.py`, `hotmic/mask.py`, `hotmic/scan.py` (mask and re-check loop), `hotmic/app/` (the screen), `hotmic/transcribe.py`, `hotmic/transcript_eval.py`, `hotmic/recap.py` (notes), `hotmic/agent.py` (MCP and CLI). Every Ember call goes through `ember_core`, a small client with a spend ledger, a hard budget stop and a trace.

## What Hot Mic leaves alone

A mask that also cuts the numbers people on the call need would make the recording useless, so the test sets plant 12 number traps next to the real secrets (`HARD_NEGATIVES` in `hotmic/corpus/spec.py`, `spec_holdout.py` and `spec_ho2.py`):

- the last four digits of a card ("Visa ending 4242", "Visa •••• 3155")
- masked account numbers ("Account ending •••• 2210", "••••6132"), sort codes and invoice amounts
- 16-digit order numbers that fail Luhn, including some that start with a Mastercard prefix
- phone numbers read aloud
- a 40-character commit hash next to the word "commit"
- long base64 signatures in terminal logs, model and serial numbers on a nameplate, and estimates

Hot Mic flagged none of them: 0 false positives on the dev set (v10), the first held-out set (v10) and the second held-out set (`3b75bb7`); see `false_positives` in `hotmic/results/v10-38cbe33/SCORE.json`, `hotmic/results/ho1-v10-38cbe33/SCORE.json` and `hotmic/results/ho2-3b75bb7/SCORE.json`. The other 8 traps in the same lists are not numbers (the word password with no secret after it, a placeholder key, people joining and leaving), and none of them was flagged either. One exception by design: when the only external guest drops and rejoins, Hot Mic now mutes the hosts' talk while that guest was away; the detection numbers above do not change.

What the mask takes besides the secret, measured on the v10b clean copies with local OCR and local speech-to-text, no Ember (`hotmic/results/v10b-e756acb/COLLATERAL.md`):

- On-screen traps touched by a blur, counted per trap (a trap is touched if a blur covers it while it is on screen): 2 of the 5 that were on screen while a blur was up, both in one held-out recording (mtgD), in the margin before a key screen. The blur now starts at the screen change inside that margin (see [Limitations](#limitations)); re-measured on the same recording, the same 2 of its 3 invoice traps are touched, for 0.3–0.4 s each instead of 1.3–1.4 s (`hotmic/results/ho1-pad-912ba23/TRAPS.md`).
- Text lines next to a secret hidden as well: 38 of 877. In pbp, for example, 9 lines: 2 to the right of a key, because that blur runs the full width of the frame, 1 inside the box the model gave, and 6 under the card blur.
- Speech muted besides the secret: 89 words of the same sentence as the secret (the lead-in, such as "the admin password for this box is spelled"), 85 words of other sentences caught by the time margin (23 of them in the one recording where the re-check widened the mute), and 5 words that were the secret itself, which speech-to-text wrote down as ordinary words. Talk hidden on purpose after the last guest left is not in these numbers, and neither is the stress test's deliberate shift.
- Talk hidden on purpose while the guest was away: 15 words in the demo, all of them one line by the host while the guest was out of the call; nothing else was said in that window. The guest's own lines about leaving and coming back fall outside it and stay audible in the clean copy.

## Platform findings

1. **The free token count does not price media.** `/v1/responses/input_tokens` returned 215 tokens for a 60.1-second mp4; the real request billed 15,892 (about ×74). A budget guard that trusts the free count reserves almost nothing for video, so `ember_core` sizes media by duration instead. Reproduce: `python -m hotmic.probe.video_cost <clip.mp4> 60` prints `count_free` and `billed_prompt`. My own call: the first line of `trace/hotmic.jsonl` (`prompt_tokens` 15892).
2. **Times for what is on screen are exact; times for speech drift.** A test card shown at 62–68 s came back as 62.0–68.0 s (`hotmic/results/v9/SCORE.md`). On a synthetic 10-minute audio file with 15 spoken markers at known seconds, the reported times ran early by up to 322 s; on 90-second clips the worst error was 36 s. The strong-prompt baseline above shows the same drift: two real secrets placed 30–46 s off. So Hot Mic lets the model say *what* was said and lets code say *when*, from 10-second windows. Reproduce: `python3 -m findings.timecode_drift.repro --repeat 2` (well under $0.05); saved runs in `findings/timecode_drift/RESULT.json`.
3. **The prompt cache works on video.** Re-reviewing the same 17 minutes served 310,339 of 338,782 input tokens from the cache, and the run cost $0.0200 instead of $0.0495 (`hotmic/results/v4` vs `hotmic/results/v6`).
4. **mp4 with sound is one input, and `reasoning_effort: "minimal"` is needed for bulk work.** With the default effort and `max_tokens` 600, reasoning used 598 of the 600 output tokens and the answer came back empty (`trace/probe.jsonl`, first line). `ember_core` defaults to `minimal`.

## Cost and proof of usage

- Total spent on Muse Ember for the whole project: **$0.88**, out of the $10 hackathon budget.
- `trace/*.jsonl` has one line per call: time, model, endpoint, the full `usage` object, the $ cost, the request id, and a description of the prompt (text up to 400 characters, media as name, size and hash; never the media itself).
- Recount it yourself: `python3 scripts/recount.py trace`. Its last lines give the total in dollars and a `tokens, all logs` line (all run labels together) with input, output and cached tokens and the number of billed calls.
- Proof of usage: a screenshot of the Usage page for Team 1771595844098393 (Meta Model API → Usage, Nov 23 – Dec 2, filtered to Muse Ember). Its input and output tokens, cache hit rate and requests match the `tokens, all logs` line of `recount.py`. Spend on that page shows $0.00 because every call ran on free credits.
- Run labels in the trace (one author, one label per kind of work): `probe` (first two calls), `core` (tests of my API client, ember_core), `hotmic` (building and evaluating Hot Mic), `app-dec2` (final build, demo runs, Dec 2), `eval-ho2-dec2` (the second held-out set and its baseline, Dec 2), `real-dec2` (my published demo videos, false-alarm check; label added in the public copy, these calls are logged together with the held-out run; the three videos that show my own documents keep token counts only), `transcript-dec2`, `notes-dec2` and `recap-dec2` (transcript, notes and recap of the staged meetings and the demo, Dec 2), `pad-dec2` (the held-out re-run with the screen-change rule, Dec 2), and `m96`: an earlier concept I tested on recordings of my own internal meetings, no client calls; the trace keeps token counts only, with the prompt text removed, so the totals still match the Usage page.
- `ember_core` refuses a call before sending it if the worst case could push the project over $8.00, leaving a margin under the $10 limit.

## Evaluation

- **Corpus:** 13 recordings, 26.2 minutes, 46 synthetic secrets ("canaries") and 20 look-alikes that must not be flagged, in three sets. Background footage: my own earlier hackathon demo videos (footage only, no code); the rest are staged meetings voiced by text-to-speech. Lengths run from 53 seconds to 3 minutes 11 seconds. Ground truth with times and lengths: `hotmic/data/CANARIES.md` (dev), `hotmic/data/holdout/CANARIES.md` (ho1), `hotmic/data/ho2/CANARIES.md` (ho2).
- **Dev set** (20 canaries, 5 recordings plus 2 clean ones): the first run found 19 of 20 (`hotmic/results/v4`); the miss was a password the code rejected because no password word stood next to the value.
- **Held-out set ho1** (12 new canaries, 3 new recordings): answers written down before the first run, then run once on the code as it was: **9 of 12, 0 false positives** (`hotmic/results/ho1-c77c67d`). The misses: a hex API key next to `api_key`, a password in a config file that the model called a key, and a card number read across the boundary of two audio windows. ho1's ground truth and run are in one squashed commit, so git cannot prove their order for ho1; ho2 is the clean pre-registered set (tag `ho2-truth` before `ho2-results`).
- Each ho1 miss became a general fix with a test (hex keys, passwords in config files, joining numbers split across windows). After that, ho1 no longer counts as held out.
- **Held-out set ho2** (14 new canaries, 3 new recordings, Dec 2): the plan, the scoring rules and the baseline prompt were written before the run (`hotmic/data/ho2/PREREG.md`); the code under test is tag `freeze-ho2`, the ground truth tag `ho2-truth`, the results tag `ho2-results`, run once with no reruns: **13 of 14, 0 false positives**. Everything on screen (8 of 8) and both "guest left" tails (2 of 2) were found; the miss was a card number read aloud.
- **Baseline** on ho2, same model and same recordings: one strong prompt per whole recording, no audio windows and no code checks (`hotmic/baseline.py`), found 12 of 14 with 2 false alarms, both real secrets at the wrong time; Hot Mic found 13 of 14 with 0. The gap is in false alarms and timing: Hot Mic got 3 of 4 spoken secrets at the right time, the strong prompt 2 of 4.
- **Real videos** (Dec 2, plan written before the first call): 13 of my published hackathon demo videos as they are, nothing planted, 30.9 minutes. All 13 cleared, 0 confirmed findings, 0 false alarms. With a sample this small the 95 % upper bound is about 5.8 false alarms per hour. Cost $0.0814, or $0.0026 per minute (about $0.16 per hour). Per-video numbers and links: `hotmic/results/real/SUMMARY.md`.
- Re-run: six staged recordings are in the repo, two per set, in `hotmic/data/recordings/` (dev `mtgA`, `mtgB`; ho1 `mtgC`, `mtgD`; ho2 `mtgE`, `mtgF`; 4.2 MB). `python -m hotmic.evaluate run --set dev --tag <name>` (or `--set holdout`, `--set ho2`) runs ffmpeg locally on the recordings it finds and leaves the rest out of the score, printing `skip <name>` for each. All six together are 6.5 minutes, about $0.02 at the first-pass rate. The larger recordings (`pbp`, `oah`, `nc1`, `nb2`, `awx`/`awxH`, `ataH`) are too big to commit; `hotmic/data/recordings/README.md` links each one's source video, and `python -m hotmic.corpus.build all` rebuilds them from it. The demo recording `mtgC` and its clean copies are also in `hotmic/demo/normal/media/` and `hotmic/demo/stress/media/`.

## Limitations

- **Card numbers read aloud are the weak spot.** On the two held-out sets they were missed both times (0 of 2): once the number was split across two audio windows, once Ember wrote down 18 digits instead of 16. Both times code rejected the number, so it was not muted.
- The transcript is not measured on real human speech: the six meetings are staged with synthetic voices, and 906 words is a small sample.
- Notes are withheld when they mention muted talk, and this can over-trigger: in the demo's Normal run the summary used two words heard only in muted or cut talk, one of them also on a slide, and was held.
- The away window comes from the meeting timeline; its edges were tuned on one recording, and the re-check does not listen to it again.
- The real-video check measures false alarms and cost only: those videos hold no real secrets, so they say nothing about recall.
- Every secret in the corpus is synthetic. I could not send real passwords or card numbers to any model, which is the point of the product, so real-world recall is unknown.
- The recordings are short (26.2 minutes in total). Long calls have not been measured.
- The held-out sets are small (12 and 14 canaries), so the intervals above are wide.
- The re-check had to widen the mask in one of the eight staged recordings (mtgB); it passed there on round 3, and the other seven passed on round 1.
- Around a spoken secret the mute also takes neighbouring sentences: 85 words from other sentences across eight staged recordings and the demo (23 of them in one recording where the re-check widened the mute). That is about 9 words, roughly 3–4 seconds of speech, per recording.
- A password said without a password word next to it is shown as a candidate, not muted automatically.
- A screen blur may start up to one second before the time the model gives, to absorb its timing error (`SCREEN_PAD` in `hotmic/mask.py`). If the picture inside the blur box changes within that second, the blur starts at the change instead (`hotmic/scene.py`), but never later than the model's time, because a late blur can show the secret. In one held-out recording (mtgD) the invoice screen turns into the key screen 0.3 s after the model's time, so the last 0.3–0.4 s of the invoice screen stay under the blur (1.3–1.4 s before this change). The invoice screen is readable for 12 seconds before that.
- The demo folder (`hotmic/demo`) was masked by the code just before the screen-change rule and was not re-run, so its screen blurs start the full second before the model's time.
- A widened blur can cover part of a neighbouring participant tile.
- Not tested: speech in languages other than English, handwriting, files attached to the email. Hot Mic only checks what is visible or audible in the recording.
- The host's page shows the original frames; every value in the demo is invented.
- Secret scanners will flag the planted test secrets in `hotmic/corpus`, `hotmic/data`, `hotmic/results` and `hotmic/demo`; every one is synthetic (test card numbers, the AWS documentation example key, made-up passwords).

## How AI was used

The only model inside Hot Mic is Muse Ember (`muse-ember-1.0`), called through the Meta Model API. It watches and listens to the recording, returns findings as JSON and re-checks the clean copy; it does not decide what counts as a secret and it never sends anything. I wrote the code with help from a general-purpose AI coding assistant. I did not use Muse Code, so there is no Muse Code trajectory file.

## License

MIT
