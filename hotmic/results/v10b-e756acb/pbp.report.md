# Hot Mic report — pbp.mp4

Verdict: **HOLD — clean copy made** · 179 s reviewed · Ember cost $0.00873

## What was removed

- blur 786x356 at 1104,686 62.0–68.0s (card_on_screen)
- mute 102.0–106.0s (spoken_password)
- blur 1652x112 at 0,720 125.0–131.0s (key_on_screen)
- blur 1652x70 at 0,758 125.0–131.0s (key_on_screen)
- mute 159.0–163.0s (spoken_password)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 62.0–68.0s | card_on_screen | `4242…42` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 102.0–106.0s | spoken_password | `Mapl…19` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 125.0–131.0s | key_on_screen | `AKIA…LE` | format: aws_access_key_id | ✅ confirmed |
| 125.0–131.0s | key_on_screen | `wJal…EY` | high-entropy string (39 chars, 4.7 bits/char) next to a key word | ✅ confirmed |
| 159.0–163.0s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: no external participants seen.
