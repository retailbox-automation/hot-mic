# Hot Mic report — nc1.mp4

Verdict: **HOLD — clean copy made** · 176 s reviewed · Ember cost $0.00432

## What was removed

- blur 398x138 at 1182,686 30.0–39.8s (card_on_screen)
- mute 82.0–86.0s (spoken_password)
- blur 1912x126 at 6,790 110.0–114.0s (key_on_screen)
- blur 1916x112 at 2,796 110.0–117.5s (key_on_screen)
- mute 141.0–145.0s (spoken_card)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 30.0–39.8s | card_on_screen | `3782…05` | Luhn-valid amex number (15 digits) | ✅ confirmed |
| 82.0–86.0s | spoken_password | `sunf…99` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 110.0–114.0s | key_on_screen | `eyJh…4c` | format: jwt | ✅ confirmed |
| 110.0–117.5s | key_on_screen | `eyJh…n0` | format: jwt | ✅ confirmed |
| 141.0–145.0s | spoken_card | `4111…11` | Luhn-valid visa number (16 digits) | ✅ confirmed |

Participants: no external participants seen.
