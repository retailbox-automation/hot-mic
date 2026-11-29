# Hot Mic report — mtgA.mp4

Verdict: **HOLD — clean copy made** · 80 s reviewed · Ember cost $0.00185

## What was removed

- blur 732x216 at 132,316 28.0–35.5s (card_on_screen)
- blur 736x28 at 258,212 36.0–41.0s (key_on_screen)
- blur 1274x64 at 4,250 36.0–41.0s (key_on_screen)
- mute 71.0–77.0s (spoken_password)
- cut everything after 54.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 28.0–35.5s | card_on_screen | `6011…17` | Luhn-valid discover number (16 digits) | ✅ confirmed |
| 36.0–41.0s | key_on_screen | `AKIA…LE` | format: aws_access_key_id | ✅ confirmed |
| 36.0–41.0s | key_on_screen | `wJal…EY` | high-entropy string (40 chars, 4.7 bits/char) next to a key word | ✅ confirmed |
| 71.0–77.0s | spoken_password | `copp…42` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: last external participant left at 54.0s.
