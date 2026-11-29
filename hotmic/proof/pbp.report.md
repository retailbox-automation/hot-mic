# Hot Mic report — pbp.mp4

Verdict: **HOLD — clean copy made** · 179 s reviewed · Ember cost $0.00374

## What was removed

- blur 574x232 at 1124,682 62.0–68.0s (card_on_screen)
- mute 104.0–108.0s (spoken_password)
- blur 1368x224 at 6,622 125.0–130.5s (key_on_screen)
- mute 161.5–164.0s (spoken_password)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 62.0–68.0s | card_on_screen | `4242…42` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 104.0–108.0s | spoken_password | `Mapl…19` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 125.0–130.5s | key_on_screen | `wJal…EY` | high-entropy string (40 chars, 4.6 bits/char) next to a key word | ✅ confirmed |
| 161.5–164.0s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: no external participants seen.
