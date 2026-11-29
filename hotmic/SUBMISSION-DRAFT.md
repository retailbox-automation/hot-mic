# Hot Mic — submission draft (EN) · NOT SUBMITTED · numbers marked ⏳ are filled from `results/` only

**Tagline:** A recording doesn't leave the team until Muse Ember has watched and heard all of it.

**Problem statement fit:** *Beyond Text, Under Budget* (recordings and screen sessions → actions) and
*Cheap Enough to Run on Everything* (review every recording, not a sample).

## Inspiration

In September 2024 an AI notetaker kept recording after a call and sent the investors' private conversation to
everyone invited; the deal fell apart ([Fortune](https://fortune.com/2024/10/06/ai-assistants-ratting-out-for-badmouthing-coworkers/)).
In 2025 a class action claimed a notetaker records private work conversations
([WUNC](https://www.wunc.org/2025-08-15/class-action-suit-claims-otter-ai-secretly-records-private-work-conversations)).
This autumn AI agents pushed more than 13,000 internal screenshots into public repositories
([Tom's Hardware](https://www.tomshardware.com/tech-industry/cyber-security/ai-agents-inadvertently-leak-13-000-internal-screenshots-from-organizations-list-of-companies-includes-fortune-500-and-a-frontier-ai-lab)).

It happened to us in a smaller way: this October a full card number showed up in screenshots of a payment
form, more than once (⏳ wording and dates to be confirmed by Mikhail; the screenshots themselves never leave our
machines). Our meeting bot sends recaps to clients by itself. Nobody re-watches an
hour of recording before it goes out — so we built the thing that does.

## What it does

Before a recording is sent, Hot Mic gives the mp4 — picture and sound together — to Muse Ember, minute by minute,
and gets back every moment a secret is exposed: a password said aloud, a card number on screen, an API key in a
terminal, and the moment the last guest left the call while the team kept talking. Code then checks each
finding (Luhn and card networks, key formats, a real value after "password", the participant timeline), and
ffmpeg mutes, blurs or cuts exactly those moments. A clean copy and a one-screen report go out instead.

## How we built it

- **Ember, natively multimodal:** 60-second mp4 chunks with sound for the screen and the call's participants,
  plus 10-second audio windows for speech; strict JSON schema output; `reasoning_effort: minimal`.
- **Closed loop:** after masking, Ember re-listens and re-looks at the clean copy; anything still readable or
  audible widens the mask and redoes it, or holds the recording for a human.
- **The model proposes, code decides:** deterministic verifiers reject masked numbers ("Visa ending 4242"),
  16-digit order numbers that fail Luhn, receipt signatures and hashes, and "we email a password reset link".
- **Exit rule:** the cut point is where the *last external* participant leaves — not the first one.
- **Masking:** one ffmpeg command per recording (mute 3 s before / 1 s after, blur the box ±1 s with the card's
  expiry/CVC row and the rest of a key's line, cut the tail).
- **Budget guard:** every call goes through a client with a spend ledger, a hard stop and a full trace.

## Results

- On a **held-out set** whose answers were committed before the first run: **9 of 12** planted synthetic secrets
  found, **0 false positives**. The three misses (a hex API key, a password in a config file, a card number read
  across two audio windows) became fixes with tests; after them: 20 of 20 on the dev set and 12 of 12 on the
  (no longer held-out) set, still **0 false positives** in 22 minutes that include two clean recordings and ten
  look-alikes (a sandbox "Visa ending 4242", receipt signatures, a 16-digit order number that fails Luhn, a phone
  number read aloud, a guest who drops and rejoins, "we email a password reset link").
- Reviewing a minute of recording costs **$0.0029** the first time and **$0.0012** again (prompt cache):
  about **$0.17 per hour** of meetings. ⏳ team-scale example to be filled with a real monthly volume.
- After masking, Ember listens to the clean copy and looks at it again: no password heard, no card or key
  readable — while the same check on the original reads all of them.

## Platform findings

1. The free `/v1/responses/input_tokens` count does not price media: 215 tokens for a 60-second mp4 that billed
   15,892 (×74). A budget guard built on it reserves almost nothing for video. We size media by duration.
2. Ember's times for on-screen events are exact to the second; its times for speech drift by tens of seconds.
   So we let the model say *what* was said and let code say *when*, from short audio windows.
3. The prompt cache applies to video: a re-review served 92 % of input tokens from the cache.

## Built during the hackathon

All code in this repository was written between Nov 23 and Dec 2, 2026 (see commit history). The corpus
carriers are our own earlier published demo videos and staged TTS meetings; every secret in them is synthetic.
⏳ Related earlier work (Context Firewall, NEAR, submitted Nov 14 — text-only) shares no code with this; confirm
authorship and wording before submitting.

## Challenges / what's next ⏳
