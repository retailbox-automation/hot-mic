# Hot Mic report — oah.mp4

Verdict: **HOLD — clean copy made** · 191 s reviewed · Ember cost $0.00365

## What was removed

- blur 698x138 at 1176,140 40.0–46.0s (card_on_screen)
- mute 71.5–75.5s (spoken_password)
- blur 816x238 at 1102,598 95.0–100.5s (key_on_screen)
- blur 1920x196 at 0,656 150.0–167.0s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 40.0–46.0s | card_on_screen | `5555…44` | Luhn-valid mastercard number (16 digits) | ✅ confirmed |
| 71.5–75.5s | spoken_password | `hunt…er` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 95.0–100.5s | key_on_screen | `----…--` | format: private_key_block | ✅ confirmed |
| 150.0–167.0s | key_on_screen | `post…pp` | format: url_with_password | ✅ confirmed |

Participants: no external participants seen.
