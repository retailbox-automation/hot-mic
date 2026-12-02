# Hot Mic report — oah.mp4

Verdict: **HOLD — clean copy made** · 191 s reviewed · Ember cost $0.00887

## What was removed

- blur 698x138 at 1166,140 40.0–46.0s (card_on_screen)
- mute 72.0–76.8s (spoken_password)
- blur 946x294 at 972,554 95.0–101.0s (key_on_screen)
- blur 1920x244 at 0,646 150.0–156.5s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 40.0–46.0s | card_on_screen | `5555…44` | Luhn-valid mastercard number (16 digits) | ✅ confirmed |
| 72.0–76.8s | spoken_password | `hunt…er` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 95.0–101.0s | key_on_screen | `MIIE…Ro` | format: private_key_block | ✅ confirmed |
| 150.0–156.5s | key_on_screen | `post…pp` | format: url_with_password | ✅ confirmed |

Participants: no external participants seen.
