# Hot Mic report — mtgD.mp4

Verdict: **HOLD — clean copy made** · 53 s reviewed · Ember cost $0.00154

## What was removed

- blur 1058x36 at 160,240 25.0–29.0s (key_on_screen)
- mute 47.5–51.5s (spoken_password)
- cut everything after 34.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 21.0–25.0s | spoken_card | `1113…00` | 37 digits — not a card number length | — rejected |
| 25.0–29.0s | key_on_screen | `7c3f…8c` | high-entropy string (32 chars, 3.9 bits/char) next to a key word | ✅ confirmed |
| 47.5–51.5s | spoken_password | `pape…11` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: last external participant left at 34.0s.
