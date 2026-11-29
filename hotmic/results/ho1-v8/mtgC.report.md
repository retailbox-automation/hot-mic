# Hot Mic report — mtgC.mp4

Verdict: **HOLD — clean copy made** · 57 s reviewed · Ember cost $0.00117

## What was removed

- blur 732x216 at 132,276 28.5–32.5s (card_on_screen)
- blur 588x46 at 192,268 32.5–40.5s (key_on_screen)
- mute 37.0–41.0s (spoken_password)
- cut everything after 44.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 28.5–32.5s | card_on_screen | `5105…00` | Luhn-valid mastercard number (16 digits) | ✅ confirmed |
| 32.5–40.5s | key_on_screen | `Copp…31` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 37.0–41.0s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: last external participant left at 44.0s.
