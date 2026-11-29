# Hot Mic report — nc1.mp4

Verdict: **HOLD — clean copy made** · 176 s reviewed · Ember cost $0.00421

## What was removed

- blur 748x184 at 1142,684 30.0–40.0s (card_on_screen)
- mute 81.5–85.5s (spoken_password)
- blur 1920x126 at 0,794 109.8–117.5s (key_on_screen)
- blur 1920x140 at 0,772 110.0–114.0s (key_on_screen)
- mute 141.0–145.0s (spoken_card)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 30.0–40.0s | card_on_screen | `3782…05` | Luhn-valid amex number (15 digits) | ✅ confirmed |
| 81.5–85.5s | spoken_password | `sunf…99` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 109.8–117.5s | key_on_screen | `eyJh…4c` | format: jwt | ✅ confirmed |
| 110.0–114.0s | key_on_screen | `eyJh…4c` | format: jwt | ✅ confirmed |
| 141.0–145.0s | spoken_card | `4111…11` | Luhn-valid visa number (16 digits) | ✅ confirmed |

Participants: no external participants seen.
