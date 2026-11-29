# Hot Mic report — nc1.mp4

Verdict: **HOLD — clean copy made** · 176 s reviewed · Ember cost $0.00528

## What was removed

- blur 648x70 at 1230,638 30.0–36.0s (card_on_screen)
- mute 80.0–83.0s (spoken_password)
- blur 1422x112 at 0,936 110.0–116.0s (key_on_screen)
- mute 140.0–145.0s (spoken_card)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 30.0–36.0s | card_on_screen | `3782…05` | Luhn-valid amex number (15 digits) | ✅ confirmed |
| 80.0–83.0s | spoken_password | `sunf…99` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 110.0–116.0s | key_on_screen | `eyJh…g0` | format: jwt | ✅ confirmed |
| 140.0–145.0s | spoken_card | `4111…11` | Luhn-valid visa number (16 digits) | ✅ confirmed |

Participants: no external participants seen.
