# Hot Mic report — pbp.mp4

Verdict: **HOLD — clean copy made** · 179 s reviewed · Ember cost $0.00568

## What was removed

- blur 874x294 at 1044,634 62.0–68.0s (card_on_screen)
- mute 100.0–104.0s (spoken_password)
- mute 111.0–115.0s (spoken_password)
- blur 636x168 at 88,800 125.0–129.0s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 62.0–68.0s | card_on_screen | `4242…42` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 100.0–104.0s | spoken_password | `Mapl…19` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 111.0–115.0s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 125.0–129.0s | key_on_screen | `AKIA…EY` | format: aws_access_key_id | ✅ confirmed |

Participants: no external participants seen.
