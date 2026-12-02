# Hot Mic transcript — measurement on the staged meetings

Written 2026-12-02T20:59:03Z by `python -m hotmic transcript-eval`. Recordings: the ORIGINAL staged meetings (macOS TTS voices, not live people). Reference: the script lines of `hotmic/corpus/spec*.py`. Ember: Muse Ember via the Meta Model API.

NOT FOR DECISION — 906 words, staged recordings, synthetic voices. (906 = whitespace words of the script lines of the six meetings; 856 after numbers are joined, the count WER and speaker accuracy use.) Approach: `whole` (one Ember call per recording), chosen on mtgA + mtgB against `chunks` (B = 60 s pieces, 6 s overlap, product chunker) — see the last section. mtgC and mtgD are shorter than 60 s, so there B = A.

Prompt v2 (now): each line about 8 s at most, a longer turn split at sentence ends with its own start and end. Kept by the rule set before the run: the new point estimate must not be worse than the worst bound of the v1 interval (WER norm ≤ 3.7 %, speaker right ≥ 98.8 %).

- was (prompt v1): WER norm 2.2 % [1.0–3.7], speaker right 99.5 % [98.8–100.0], WER raw 15.3 %, start err median 1.00 s
- now (prompt v2): WER norm 1.6 % [0.7–2.7], speaker right 100.0 % [100.0–100.0], WER raw 13.5 %, start err median 0.73 s

## Approach `whole`, prompt v2 (now) — **NOT FOR DECISION** (856 reference words < 1 000)

| meeting | ref words | WER raw | WER norm | speaker right | start err (median) | lines timed | calls | Ember $ | wall s |
|---|---|---|---|---|---|---|---|---|---|
| mtgA | 183 | 14.0 % | 1.6 % | 100.0 % | 0.73 s | 15/15 | 1 | 0.00260 | 6.9 |
| mtgB | 144 | 9.0 % | 2.8 % | 100.0 % | 0.89 s | 13/13 | 1 | 0.00230 | 5.0 |
| mtgC | 136 | 16.2 % | 0.7 % | 100.0 % | 0.42 s | 11/11 | 1 | 0.00195 | 4.3 |
| mtgD | 99 | 13.8 % | 1.0 % | 100.0 % | 1.00 s | 9/9 | 1 | 0.00164 | 3.9 |
| mtgE | 150 | 14.3 % | 0.7 % | 100.0 % | 0.38 s | 12/12 | 1 | 0.00235 | 4.7 |
| mtgF | 144 | 13.5 % | 2.8 % | 100.0 % | 0.76 s | 13/13 | 1 | 0.00211 | 6.3 |
| **total** | 856 | 13.5 % | 1.6 % | 100.0 % | 0.73 s | 73/73 | | 0.01295 | 31.1 |

95 % bootstrap over reference lines: WER norm 0.7 %–2.7 % · speaker right 100.0 %–100.0 % · start err median 0.61 s–0.80 s

## Before: approach `whole`, prompt v1 (no length limit per line) — **NOT FOR DECISION** (856 reference words < 1 000)

| meeting | ref words | WER raw | WER norm | speaker right | start err (median) | lines timed | calls | Ember $ | wall s |
|---|---|---|---|---|---|---|---|---|---|
| mtgA | 183 | 16.1 % | 3.3 % | 98.9 % | 4.73 s | 15/15 | 1 | 0.00254 | 7.3 |
| mtgB | 144 | 7.6 % | 2.8 % | 100.0 % | 1.12 s | 13/13 | 1 | 0.00214 | 5.6 |
| mtgC | 136 | 16.2 % | 0.0 % | 100.0 % | 0.69 s | 11/11 | 1 | 0.00195 | 5.6 |
| mtgD | 99 | 30.1 % | 4.0 % | 98.0 % | 1.00 s | 9/9 | 1 | 0.00179 | 4.6 |
| mtgE | 150 | 11.2 % | 0.7 % | 100.0 % | 0.53 s | 12/12 | 1 | 0.00224 | 4.2 |
| mtgF | 144 | 13.5 % | 2.8 % | 100.0 % | 0.95 s | 13/13 | 1 | 0.00224 | 5.1 |
| **total** | 856 | 15.3 % | 2.2 % | 99.5 % | 1.00 s | 73/73 | | 0.01289 | 32.4 |

95 % bootstrap over reference lines: WER norm 1.0 %–3.7 % · speaker right 98.8 %–100.0 % · start err median 0.87 s–1.12 s

## A vs B on mtgA + mtgB (choice of approach, prompt v1)

B = 60 s pieces, 6 s overlap (product chunker): the pieces `media/hotmic/work/chunks/<mtg>/<mtg>_c00.mp4`, `_c01.mp4` cut by `hotmic/chunker.py` from the original recordings (boundaries checked: 0–60 s and 54–80.01 s for mtgA, 0–60 s and 54–65.67 s for mtgB, equal to `plan_chunks(duration, 60, 6)` and to the file lengths); no new cutting.

Chosen: **whole** — normalised WER 3.1 % [1.3–5.3] vs 13.8 % [3.2–28.2]; speaker right 99.4 % [98.0–100.0] vs 87.8 % [73.2–98.7]; 2 calls vs 4. B lost 3 of 28 reference lines, all starting at or after the seam (55.2 s in mtgA; 56.3 s and 60.1 s in mtgB). The per-piece answers were not stored, so whether the second piece returned them with shifted times or not at all is not known. Same sample of 327 words: NOT FOR DECISION.

### Approach `whole` — **NOT FOR DECISION** (327 reference words < 1 000)

| meeting | ref words | WER raw | WER norm | speaker right | start err (median) | lines timed | calls | Ember $ | wall s |
|---|---|---|---|---|---|---|---|---|---|
| mtgA | 183 | 16.1 % | 3.3 % | 98.9 % | 4.73 s | 15/15 | 1 | 0.00254 | 7.3 |
| mtgB | 144 | 7.6 % | 2.8 % | 100.0 % | 1.12 s | 13/13 | 1 | 0.00214 | 5.6 |
| **total** | 327 | 12.4 % | 3.1 % | 99.4 % | 1.37 s | 28/28 | | 0.00468 | 12.9 |

95 % bootstrap over reference lines: WER norm 1.3 %–5.3 % · speaker right 98.0 %–100.0 % · start err median 1.24 s–1.87 s

### Approach `chunks` — **NOT FOR DECISION** (327 reference words < 1 000)

| meeting | ref words | WER raw | WER norm | speaker right | start err (median) | lines timed | calls | Ember $ | wall s |
|---|---|---|---|---|---|---|---|---|---|
| mtgA | 183 | 24.4 % | 13.1 % | 88.5 % | 1.30 s | 14/15 | 2 | 0.00290 | 5.3 |
| mtgB | 144 | 19.3 % | 14.6 % | 86.8 % | 0.99 s | 11/13 | 2 | 0.00253 | 4.5 |
| **total** | 327 | 22.2 % | 13.8 % | 87.8 % | 1.23 s | 25/28 | | 0.00543 | 9.8 |

95 % bootstrap over reference lines: WER norm 3.2 %–28.2 % · speaker right 73.2 %–98.7 % · start err median 0.94 s–1.35 s

