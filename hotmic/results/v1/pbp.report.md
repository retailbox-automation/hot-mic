# Hot Mic report — pbp.mp4

Verdict: **HOLD — clean copy made** · 179 s reviewed · Ember cost $0.00518

## What was removed

- blur 826x84 at 1092,670 62.0–68.0s (card_on_screen)
- mute 100.0–104.0s (spoken_password)
- mute 110.0–115.0s (spoken_password)
- blur 1148x140 at 58,738 125.0–131.0s (key_on_screen)
- blur 1148x98 at 58,776 125.0–131.0s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 62.0–68.0s | card_on_screen | `4242…42` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 100.0–104.0s | spoken_password | `Mapl…19` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 110.0–115.0s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 125.0–131.0s | key_on_screen | `AKIA…LE` | format: aws_access_key_id | ✅ confirmed |
| 125.0–131.0s | key_on_screen | `wJal…EY` | high-entropy string (40 chars, 4.7 bits/char) next to a key word | ✅ confirmed |

Participants: no external participants seen.
