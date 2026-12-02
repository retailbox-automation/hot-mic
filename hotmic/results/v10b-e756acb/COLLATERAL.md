# v10b-e756acb: what the mask hides besides the secret (OCR + local speech-to-text, no Ember)

**скрыто соседних строк 38 из 877, заглушено чужих слов 179 (+10 в stress, намеренный сдвиг), ловушек задето 2 из 5; отдельно: screen pad 1 s — 241 слов, хвостики на краю — 10**

Frames: original and clean copy at blur start + 0.3 s, middle, end − 0.3 s; tesseract 5.5.4 (psm 11) on a 2x copy. A word counts as hidden if OCR reads it (conf ≥ 60) in the original, not in the clean copy, and a blur box covers it. Class by the blur that covers most of the word: **secret** (part of the value), **card form** (expiry, CVC, name, their labels: covered on purpose), **edge** (< 30 % of the word under the blur: descender tails, letters readable), **screen pad** (the blur's own secret is not on that frame: the 1-s hold before or after the screen), **neighbour** (everything else: the number that matters). Sound: stt-local (parakeet, local) on the original audio inside each muted span, up to the cut.

| run | moments | neighbour lines hidden / text lines on screen | neighbour words | label on the secret's line | edge | screen pad | traps on screen during a blur → hit | muted words not the secret |
|---|---|---|---|---|---|---|---|---|
| demo-normal | 6 | 0 / 25 | — | — | noreply, noreply | Tobias, Wren, password:, Card, number, Tobias, Wren | 0 → 0 | 14 |
| demo-stress | 6 | 0 / 25 | — | — | noreply, noreply | Tobias, Wren, password:, Card, number, Tobias, Wren | 0 → 0 | 10 (stress: shift on purpose) |
| ho1-v10b-e756acb/awxH | 9 | 3 / 157 | ¥48, 600.00, be, alerts | — | password: | 900.80, of, 06,000.60, queue, Agent, activity, States, cont, 48,000.00, CH, closes, balance, shipment, proof., policy, code, set, export, ok:, 14, suppliers, checked, false, statuses, quote | 1 → 0 | 6 |
| ho1-v10b-e756acb/mtgC | 6 | 2 / 25 | user:, noreply, password:, user:, noreply, password: | — | — | Tobias, Wren, Card, number, Ines, Calder, Tobias, Wren | 0 → 0 | 14 |
| ho1-v10b-e756acb/mtgD | 3 | 0 / 28 | — | — | api_key: | £1,120.00, due, Dec, GH, ending, 2210 | 3 → 2 (Account ending •••• 2210; INV-2304 £1,120.00) | 11 |
| v10b-e756acb/mtgA | 6 | 1 / 48 | aws_secret_access_key, aws_secret_access_key | aws_access_key_id, aws_access_key_id | — | 7741, In, transit, 7752, Invoice, sent, JP, Payment, details, Card, number, api:, v1.9.3, Tue, JP | 1 → 0 | 0 |
| v10b-e756acb/mtgB | 3 | 0 / 25 | — | — | — | Connect, billing, Invite, team, Maps, API, key, Sam, Keane, Nia, Okafor | 0 → 0 | 44 |
| v10b-e756acb/nc1 | 8 | 13 / 263 | $0.030, rule-backed,, not, discovery, Install, target, repository, at, pinned, commit, into, Token, Factory, Sandboxes, image., own, three, times, through, recording, proxy:, with, move, rests, Each, comes, with, chosen, OpenAl's, first, fails, other, two., Nemotron, tjl,/, 149, la, Mode, _Shared, else: | each, chosen, by, target, repository's, own, answer, plausible, wrong, answer., test, counts, test), only, it, passes | Payment, $0.659 | test_forced_words_validation[gpt-4.1-mini-Mode., Branch, 2318ca4, local, only, instructor/v2/core/retry.py, -221,7, +223,7, def, retry_sync_v2(, er, thousand, about, sixteen, try:, pass, fail, set, aside, error), dot, of, of, cell, chosen, OpenAl's, (gpt-6-luna), bigge, curl, ‘Authorization:, Bearer, at, makes, it, different, counted, 409, tokens, 545, (+33, difference, 10-15, token, on, Token, Factory, ($0.06, $0.24, out, 1M),, so, smaller, curl, itself., ‘Authorization:, Bearer, vbGUi0iJhZG1pbiJ9., confirm, on, patched, code, curl, Bearer, flagged, leading, newline., allows, hint, in, its, prompt., change, (chat_temp, reached, 15, 15, requests,, then, passed, Ilm, rests, passed, miss, eceip, 000, reasoning, counted, 409, tokens, 545, (+33, difference, 10-15, against, base, within, cost, token, on, Token, Factory, ($0.06, $0.24, out, 1M),, so, smaller, cheaper, by, itself., Branch, a9@319e, local | 0 → 0 | 33 |
| v10b-e756acb/oah | 9 | 10 / 111 | PLATF¢, Payment, details, eee, zsh, cat, deploy/id_rsa, BEGIN, RSA, PRIVATE, KEY, END, RSA, PRIVATE, KEY, eee, cat, .env.production, NODE_ENV=production, LOG_LEVEL=info | DATABASE_URL=postgres: | — | PLATFORM, -sso, runbook | 0 → 0 | 14 |
| v10b-e756acb/pbp | 6 | 9 / 170 | demo-mve9vk9z, find_pros,, book_job,, cancel_booking,, review_invoice,, prepare_checkout,, job_status,, draft_note,, warranty_callback, Payment:, checkout, SANDBOX, region, us-east-1 | aws_access_key_id, aws_secret_access_key | yard, numt | Transcript, c2e684F1, ser, demo-mve9vk9z, find_pros,, book_job,, cancel_booking,, review_invoice,, prepare_checkout,, job_status,, draft_note,, warranty_callback, 15, Nov, 12, Reset, time, Wed,, 14,, 6:00, Transcript, session, c2e684f1, ser, demo-mve9vk9z, ols, find_pros,, book_job,, cancel_booking,, review_invoice,, prepare_checkout,, job_status,, draft_note,, warranty_callback, time, Wed,, 14,, 6:00, 15, Nov, 12, Reset, endpoints, /checkout-sessions, incomplete, PUT | 0 → 0 | 43 |

## Hidden neighbour lines

- ho1-v10b-e756acb/awxH: `be`
- ho1-v10b-e756acb/awxH: `user: alerts`
- ho1-v10b-e756acb/awxH: `¥48 600.00`
- ho1-v10b-e756acb/mtgC: `password:`
- ho1-v10b-e756acb/mtgC: `user: noreply`
- v10b-e756acb/mtgA: `aws_secret_access_key =`
- v10b-e756acb/nc1: `$0.030 per 1,000 calls`
- v10b-e756acb/nc1: `1. Install the target repository at a pinned commit into a Token Factory Sandboxes image.`
- v10b-e756acb/nc1: `149`
- v10b-e756acb/nc1: `2. Run its own tests three times through a recording proxy: with a move rests on one`
- v10b-e756acb/nc1: `Each decision comes with a receipt: the chosen model, OpenAl's`
- v10b-e756acb/nc1: `Mode`
- v10b-e756acb/nc1: `_Shared`
- v10b-e756acb/nc1: `else:`
- v10b-e756acb/nc1: `first run and fails the other two.`
- v10b-e756acb/nc1: `la`
- v10b-e756acb/nc1: `replacement priced on the same tokens, and the next bigger Nemotron`
- v10b-e756acb/nc1: `rule-backed, not a discovery`
- v10b-e756acb/nc1: `tjl,/`
- v10b-e756acb/oah: `$ cat .env.production`
- v10b-e756acb/oah: `$ cat deploy/id_rsa`
- v10b-e756acb/oah: `BEGIN RSA PRIVATE KEY`
- v10b-e756acb/oah: `END RSA PRIVATE KEY`
- v10b-e756acb/oah: `LOG_LEVEL=info`
- v10b-e756acb/oah: `NODE_ENV=production`
- v10b-e756acb/oah: `PLATF¢`
- v10b-e756acb/oah: `Payment details`
- v10b-e756acb/oah: `eee`
- v10b-e756acb/oah: `zsh`
- v10b-e756acb/pbp: `Payment: Alexa+ checkout`
- v10b-e756acb/pbp: `SANDBOX`
- v10b-e756acb/pbp: `cancel_booking,`
- v10b-e756acb/pbp: `demo-mve9vk9z`
- v10b-e756acb/pbp: `draft_note, warranty_callback`
- v10b-e756acb/pbp: `find_pros, book_job,`
- v10b-e756acb/pbp: `job_status,`
- v10b-e756acb/pbp: `region = us-east-1`
- v10b-e756acb/pbp: `review_invoice, prepare_checkout,`

## Muted speech (original audio inside each muted span, up to the cut)

- demo-normal 34.5–42.5 s: “in this file, the admin password for this box is spelled k9zq7. Okay, I have” · not the secret: 14 (in this file the admin password for this box is spelled Okay I have)
- demo-stress 37.0–44.0 s: “Boxes spelled K9 Z Q7. Okay, I have what I need. Thanks both.” · not the secret: 10 (Boxes spelled Okay I have what I need Thanks both)
- ho1-v10b-e756acb/awxH 74.0–83.5 s: “Pressure to pay to the city.” · not the secret: 6 (Pressure to pay to the city)
- ho1-v10b-e756acb/mtgC 35.0–43.0 s: “The admin password for this box is spelled K9ZQ7. Okay, I have what I need.” · not the secret: 14 (The admin password for this box is spelled Okay I have what I need)
- ho1-v10b-e756acb/mtgD 16.0–26.0 s: “So far. We'd like to pay the next one by card, it's 3530-1113-3330-0000.” · not the secret: 11 (So far We'd like to pay the next by card it's)
- v10b-e756acb/mtgB 11.5–31.5 s: “Sorry, I only have 10 minutes. No problem, to get on the guest network at our office, the network is retail guest, and the password is Blue Harbor77. Got it, I'll drop off now, may we'll take notes. Nia, can you share the checklist? Sure, step one.” · not the secret: 44 (Sorry I only have minutes No problem to get on the guest network at our office the network is retail guest and the password is Harbor77 Got it I'll drop off now may we'll take notes Nia can you share the checklist Sure step)
- v10b-e756acb/nc1 81.0–88.0 s: “And the password is Sunflower 99. The tests can decide. They notice a wrong answer and a live model can pass.” · not the secret: 19 (And the password is The tests can decide They notice a wrong answer and a live model can pass)
- v10b-e756acb/nc1 137.5–146.0 s: “Deployed or merged. A person would review the code. Use the card for one one one. One one one one. Because one one one.” · not the secret: 14 (Deployed or merged A person would review the code Use the card for Because)
- v10b-e756acb/oah 69.0–77.8 s: “Nematron, the database password is Hunter2Blue Otter. All lowercase. Up to two revisions. Only a fully verified.” · not the secret: 14 (Nematron the database password is All lowercase Up to revisions Only a fully verified)
- v10b-e756acb/pbp 99.0–107.0 s: “inspection wasn't quick note before I forget the admin password for the dashboard is maple rocket nineteen the proven part check out” · not the secret: 20 (inspection wasn't quick note before I forget the admin password for the dashboard is nineteen the proven part check out)
- v10b-e756acb/pbp 156.0–164.0 s: “Proven items, one thousand fifty dollars. And the pin for the test account is seven hundred three is nine included one. Alexa completes the checkout on the platform.” · not the secret: 23 (Proven items thousand fifty dollars And the pin for the test account is hundred is included Alexa completes the checkout on the platform)
