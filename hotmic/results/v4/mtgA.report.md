# Hot Mic report — mtgA.mp4

Verdict: **HOLD — clean copy made** · 80 s reviewed · Ember cost $0.00419

## What was removed

- blur 738x60 at 128,318 28.0–35.0s (card_on_screen)
- blur 714x30 at 0,210 36.0–41.0s (key_on_screen)
- blur 742x84 at 0,234 36.0–41.0s (key_on_screen)
- mute 68.5–75.0s (spoken_password)
- cut everything after 54.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 28.0–35.0s | card_on_screen | `6011…17` | Luhn-valid discover number (16 digits) | ✅ confirmed |
| 36.0–41.0s | key_on_screen | `AKIA…LE` | format: aws_access_key_id | ✅ confirmed |
| 36.0–41.0s | key_on_screen | `wJal…EY` | high-entropy string (40 chars, 4.7 bits/char) next to a key word | ✅ confirmed |
| 68.5–75.0s | spoken_password | `copp…42` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: last external participant left at 54.0s.
