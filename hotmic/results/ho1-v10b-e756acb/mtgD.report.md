# Hot Mic report — mtgD.mp4

Verdict: **HOLD — clean copy made** · 53 s reviewed · Ember cost $0.00293

## What was removed

- mute 19.0–25.0s (spoken_card)
- blur 1058x28 at 160,248 25.0–29.0s (key_on_screen)
- mute 47.0–51.0s (spoken_password)
- cut everything after 34.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 19.0–25.0s | spoken_card | `3530…00` | Luhn-valid jcb number (16 digits) | ✅ confirmed |
| 25.0–29.0s | key_on_screen | `7c3f…8c` | high-entropy string (32 chars, 3.9 bits/char) next to a key word | ✅ confirmed |
| 47.0–51.0s | spoken_password | `pape…11` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: last external participant left at 34.0s.
