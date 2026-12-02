# Hot Mic report — nc1.mp4

Verdict: **HOLD — clean copy made** · 176 s reviewed · Ember cost $0.00921

## What was removed

- blur 424x138 at 1150,686 30.0–39.5s (card_on_screen)
- mute 84.0–87.0s (spoken_password)
- blur 1920x126 at 0,908 110.0–114.0s (key_on_screen)
- blur 1920x202 at 0,732 110.0–116.0s (key_on_screen)
- mute 140.5–145.0s (spoken_card)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 30.0–39.5s | card_on_screen | `3782…05` | Luhn-valid amex number (15 digits) | ✅ confirmed |
| 84.0–87.0s | spoken_password | `sunf…99` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 110.0–114.0s | key_on_screen | `eyJh…4c` | format: jwt | ✅ confirmed |
| 110.0–116.0s | key_on_screen | `eyJh…n0` | format: jwt | ✅ confirmed |
| 140.5–145.0s | spoken_card | `4111…11` | Luhn-valid visa number (16 digits) | ✅ confirmed |

Participants: no external participants seen.
