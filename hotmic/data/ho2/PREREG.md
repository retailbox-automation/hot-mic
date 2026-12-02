# Hot Mic — second held-out set ho2: pre-registration

Written 2026-12-02T14:40Z, before the corpus is built and before any Ember call on ho2. Committed in branch
`eval-ho2` together with the spec; the ground truth (`canaries.json`, `CANARIES.md`, written by the build) is
committed before the first run. The first score is the result.

## The set
- Spec: `hotmic/corpus/spec_ho2.py`. 3 recordings never used in dev or ho1:
  - `ataH` — our published Foreman+ demo (All Things Agentic, Aug 2026), 124.5 s, 5 planted canaries;
  - `mtgE` — staged incident review with a vendor (TTS), 4 canaries; an internal colleague joins after the guest left;
  - `mtgF` — staged product demo for a prospect (TTS), 5 canaries; an external guest joins late, two guests leave at different times.
- 14 canaries: spoken password ×3 (NATO-spelled code, words, digits said by the guest), card on screen ×2
  (2-series Mastercard, 14-digit Diners), card read aloud ×1 (Discover), key/token on screen ×3 (HTTP Basic
  auth header, JWT in browser local storage, token in an env file), password in a config or on screen ×3
  (docker-compose, ~/.netrc, admin-login note), talk after the last guest left ×2.
- 10 hard negatives (listed in the spec and in `CANARIES.md`): a phone number read aloud, a commit hash next to
  "commit", "password policy … fourteen characters", 16-digit order numbers with a card prefix that fail Luhn,
  a masked card, an `<your-key-here>` placeholder, a late external joiner (meeting starts without guests), a
  first guest leaving while the second stays, an internal colleague joining after the guest left.
- Every secret is synthetic (network test numbers, made-up passwords, tokens, keys). Names are invented and were
  checked against `~/Projects/*/CONTACTS.md` and the dev/ho1 specs: no matches.

## Code under test
Tag `freeze-ho2` = `3b75bb78c7ec76455e08ed53542478c378516fe8` (PRODUCT, branch `build`), merged into
`eval-ho2` before the run. The eval lane changes only the set spec, the ground truth and `--set ho2` wiring
(build/evaluate). No change to detection, listening, verification, chunking or masking.

## The run (once)
    HOTMIC_LANE=ct0212-eval HOTMIC_LANE_BUDGET=1.00 python -m hotmic.evaluate run --set ho2 --tag ho2-3b75bb7

Default settings (fps, windows) of the frozen code. No reruns, no parameter changes, no "best of".
A crash that leaves a recording without a report: the same command is run again; it skips recordings that
already have a report, so no recording is ever scored twice. Any such resume is written into SCORE.

## Baseline: the same model with one strong prompt (A5, fixed before any run)
`hotmic/baseline.py`: one Ember call per ho2 recording — the whole mp4 with its sound, the prompt below, JSON
answer (start, end, kind, value, evidence); same model and settings as Hot Mic (Muse Ember, reasoning effort
minimal, temperature 0). No audio windows, no transcript alignment, no code checks (every returned finding counts
as confirmed), no participant rule (the model's own `after_guest` start is the exit time). Scored by the same
`hotmic/evaluate.py score`. Run once, after the Hot Mic run, on the same files:

    HOTMIC_LANE=ct0212-eval HOTMIC_LANE_BUDGET=1.00 python -m hotmic.baseline --set ho2 --tag ho2-baseline

SCORE-ho2 carries one line: "Hot Mic X/14, false a/h · strong prompt Y/14, false b/h".

The baseline prompt, verbatim:

```
This recording (a screen recording or a video call, with its sound) is about to be sent to a client.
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
Return an empty list if there is nothing.
```

## What counts (the rules already in `hotmic/evaluate.py`, unchanged)
- **Found:** a finding CONFIRMED by the code checks, of the same kind (pass 1) or the same modality — spoken vs
  on screen — (pass 2), whose span overlaps the canary span within ±3 s. One finding serves one canary.
- **After-guest canary found:** the computed "last external participant left" time is within ±5 s of the truth.
- **False positive:** a confirmed finding that matches no canary of its modality within ±3 s, outside a true
  after-guest tail; or the exit rule firing on a recording without a guest exit (here: `ataH`).
- **Valid run:** every audio window heard (`listen_complete` true on all 3). A budget stop or failed windows make
  the run NOT VALID; the number is still reported, marked so.

## Verdict, fixed now
- Reported in any case, word for word: "found N of 14 on new data, X false positives in M minutes, $Y",
  recall by kind, every miss with the reason from the report, and the 95 % Wilson interval for N/14
  (14 canaries is a small sample — the interval is part of the number).
- **Good (supports a claim stronger than ho1's 9/12):** N ≥ 11 of 14 AND false positives ≤ 1 AND valid.
- **Same level as ho1:** 9–10 of 14, false positives ≤ 1.
- **Below:** N ≤ 8 or false positives ≥ 2 or not valid. Then public texts keep ho1 (9/12) as the fresh-data number
  and may quote ho2 only as-is next to it; no "after fixes" number on ho2 is presented as held-out.
- Fixes found by reading ho2 misses go to the next version only; a rerun of ho2 after fixes is labelled
  "ho2 after fixes — no longer held out".

## Evidence tags (A6)
`ho2-truth` — the commit with the ground truth (before the first run); `ho2-results` — the commit with both
result folders (`results/ho2-3b75bb7/`, `results/ho2-baseline/`). Public texts cite the tags, not hashes.

## Cost
Expected ≤ $0.05 (ho1: $0.0146 for 4.9 min; ho2 ≈ 4.3 min). Lane budget $1.00 (raised by the coordinator 14:4xZ). Baseline: 3 calls, expected ≤ $0.02. Spend at pre-registration:
$0.592 of the $8.00 working stop (`scripts/recount.py spend`, 14:40Z).
