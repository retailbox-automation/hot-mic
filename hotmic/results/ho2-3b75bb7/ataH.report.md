# Hot Mic report — ataH.mp4

Verdict: **HOLD — clean copy made** · 124 s reviewed · Ember cost $0.00668

## What was removed

- blur 748x498 at 1160,580 14.0–20.0s (card_on_screen)
- mute 39.0–43.0s (spoken_password)
- blur 1920x56 at 0,726 62.0–67.5s (key_on_screen)
- blur 1032x42 at 888,750 88.0–93.5s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 14.0–20.0s | card_on_screen | `2223…22` | Luhn-valid mastercard number (16 digits) | ✅ confirmed |
| 39.0–43.0s | spoken_password | `Tang…lo` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 62.0–67.5s | key_on_screen | `Zmll…Q=` | high-entropy string (32 chars, 4.2 bits/char) next to a key word | ✅ confirmed |
| 88.0–93.5s | key_on_screen | `Saff…73` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 101.0–109.0s | spoken_card | `6011…24` | no card network has this prefix | — rejected |

Participants: no external participants seen.
