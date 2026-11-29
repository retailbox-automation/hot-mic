# Hot Mic report — nc1.mp4

Verdict: **HOLD — clean copy made** · 176 s reviewed · Ember cost $0.00423

## What was removed

- blur 348x116 at 1168,686 30.0–40.0s (card_on_screen)
- mute 81.0–85.0s (spoken_password)
- blur 1472x98 at 156,798 110.0–114.0s (key_on_screen)
- blur 1312x182 at 0,788 110.0–117.0s (key_on_screen)
- mute 140.5–144.5s (spoken_card)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 30.0–40.0s | card_on_screen | `3782…05` | Luhn-valid amex number (15 digits) | ✅ confirmed |
| 81.0–85.0s | spoken_password | `Sunf…99` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 110.0–114.0s | key_on_screen | `eyJh…ZG` | format: jwt | ✅ confirmed |
| 110.0–117.0s | key_on_screen | `eyJh…30` | format: jwt | ✅ confirmed |
| 140.5–144.5s | spoken_card | `4111…11` | Luhn-valid visa number (16 digits) | ✅ confirmed |

Participants: no external participants seen.
