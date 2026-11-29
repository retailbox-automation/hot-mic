# Hot Mic report — nc1.mp4

Verdict: **HOLD — clean copy made** · 176 s reviewed · Ember cost $0.00932

## What was removed

- blur 474x42 at 1212,706 30.0–39.5s (card_on_screen)
- mute 81.5–85.5s (spoken_password)
- blur 1864x98 at 0,808 110.0–114.0s (key_on_screen)
- blur 1272x118 at 16,806 110.0–117.0s (key_on_screen)
- mute 140.5–145.0s (spoken_card)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 30.0–39.5s | card_on_screen | `3782…05` | Luhn-valid amex number (15 digits) | ✅ confirmed |
| 81.5–85.5s | spoken_password | `sunf…99` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 110.0–114.0s | key_on_screen | `eyJh…fQ` | format: jwt | ✅ confirmed |
| 110.0–117.0s | key_on_screen | `eyJh…4c` | format: jwt | ✅ confirmed |
| 140.5–145.0s | spoken_card | `4111…11` | Luhn-valid visa number (16 digits) | ✅ confirmed |

Participants: no external participants seen.
