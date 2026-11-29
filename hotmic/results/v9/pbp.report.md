# Hot Mic report — pbp.mp4

Verdict: **HOLD — clean copy made** · 179 s reviewed · Ember cost $0.00347

## What was removed

- blur 548x138 at 1136,706 62.0–68.0s (card_on_screen)
- mute 105.0–108.0s (spoken_password)
- blur 1368x42 at 44,750 125.0–130.5s (key_on_screen)
- blur 1898x42 at 10,782 125.0–130.5s (key_on_screen)
- mute 160.0–164.0s (spoken_password)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 62.0–68.0s | card_on_screen | `4242…42` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 105.0–108.0s | spoken_password | `Mapl…19` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 125.0–130.5s | key_on_screen | `AKIA…LE` | format: aws_access_key_id | ✅ confirmed |
| 125.0–130.5s | key_on_screen | `wJal…EY` | high-entropy string (40 chars, 4.7 bits/char) next to a key word | ✅ confirmed |
| 160.0–164.0s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: no external participants seen.
