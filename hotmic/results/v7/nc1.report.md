# Hot Mic report — nc1.mp4

Verdict: **HOLD — clean copy made** · 176 s reviewed · Ember cost $0.00411

## What was removed

- blur 486x162 at 1172,722 30.0–39.5s (card_on_screen)
- mute 82.0–86.0s (spoken_password)
- blur 1920x160 at 0,758 110.0–114.0s (key_on_screen)
- blur 1778x112 at 140,834 110.0–117.5s (key_on_screen)
- mute 142.0–143.0s (spoken_card)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 30.0–39.5s | card_on_screen | `3782…05` | Luhn-valid amex number (15 digits) | ✅ confirmed |
| 82.0–86.0s | spoken_password | `sunf…99` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 110.0–114.0s | key_on_screen | `eyJh…B9` | format: jwt | ✅ confirmed |
| 110.0–117.5s | key_on_screen | `eyJh…E3` | format: jwt | ✅ confirmed |
| 142.0–143.0s | spoken_card | `4111…11` | Luhn-valid visa number (16 digits) | ✅ confirmed |

Participants: no external participants seen.
