# Hot Mic report — mtgF.mp4

Verdict: **HOLD — clean copy made** · 64 s reviewed · Ember cost $0.00340

## What was removed

- blur 732x216 at 132,280 19.0–27.0s (card_on_screen)
- blur 1280x36 at 0,196 27.0–41.0s (key_on_screen)
- blur 440x36 at 176,290 41.0–46.0s (password_on_screen)
- mute 41.5–45.0s (spoken_password)
- cut everything after 51.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 19.0–27.0s | card_on_screen | `3622…67` | Luhn-valid diners number (14 digits) | ✅ confirmed |
| 27.0–41.0s | key_on_screen | `tk_7…Tz` | high-entropy string (33 chars, 5.0 bits/char) next to a key word | ✅ confirmed |
| 41.0–46.0s | password_on_screen | `Juni…90` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 41.5–45.0s | spoken_password | `…` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: last external participant left at 51.0s.
