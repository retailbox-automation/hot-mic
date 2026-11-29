# Hot Mic report — pbp.mp4

Verdict: **HOLD — clean copy made** · 179 s reviewed · Ember cost $0.00660

## What was removed

- blur 810x62 at 1096,694 62.0–68.0s (card_on_screen)
- mute 104.0–106.0s (spoken_password)
- blur 660x84 at 28,746 125.0–130.5s (key_on_screen)
- blur 660x42 at 28,782 125.0–130.5s (key_on_screen)
- mute 127.5–129.5s (spoken_password)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 62.0–68.0s | card_on_screen | `4242…42` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 104.0–106.0s | spoken_password | `Mapl…19` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 125.0–130.5s | key_on_screen | `AKIA…LE` | format: aws_access_key_id | ✅ confirmed |
| 125.0–130.5s | key_on_screen | `wJal…EY` | high-entropy string (39 chars, 4.7 bits/char) next to a key word | ✅ confirmed |
| 127.5–129.5s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: no external participants seen.
