# Hot Mic report — mtgD.mp4

Verdict: **HOLD — clean copy made** · 53 s reviewed · Ember cost $0.00295

## What was removed

- mute 44.6–48.6s (spoken_password)
- cut everything after 34.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 19.0–23.0s | spoken_card | `3530…30` | 47 digits — not a card number length | — rejected |
| 21.0–25.0s | spoken_key | `1113…00` | no known key format | — rejected |
| 25.0–29.0s | key_on_screen | `7c3f…8c` | no known key format | — rejected |
| 44.6–48.6s | spoken_password | `pape…11` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: last external participant left at 34.0s.
