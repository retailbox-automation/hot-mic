# Hot Mic report — pbp.mp4

Verdict: **HOLD — clean copy made** · 179 s reviewed · Ember cost $0.00338

## What was removed

- blur 560x306 at 1130,692 62.0–68.5s (card_on_screen)
- mute 104.5–108.0s (spoken_password)
- blur 1346x48 at 16,706 125.0–131.0s (key_on_screen)
- blur 1346x48 at 16,744 125.0–131.0s (key_on_screen)
- mute 159.0–163.0s (spoken_password)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 62.0–68.5s | card_on_screen | `4242…42` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 104.5–108.0s | spoken_password | `Mapl…19` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 125.0–131.0s | key_on_screen | `AKIA…LE` | format: aws_access_key_id | ✅ confirmed |
| 125.0–131.0s | key_on_screen | `wJal…EY` | high-entropy string (40 chars, 4.7 bits/char) next to a key word | ✅ confirmed |
| 159.0–163.0s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: no external participants seen.
