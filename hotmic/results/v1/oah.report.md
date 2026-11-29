# Hot Mic report — oah.mp4

Verdict: **HOLD — clean copy made** · 191 s reviewed · Ember cost $0.00554

## What was removed

- blur 648x98 at 1192,138 40.0–45.5s (card_on_screen)
- mute 64.0–68.0s (spoken_password)
- blur 870x168 at 1048,584 95.0–101.0s (key_on_screen)
- blur 1350x140 at 0,738 150.0–156.0s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 40.0–45.5s | card_on_screen | `5555…44` | Luhn-valid mastercard number (16 digits) | ✅ confirmed |
| 64.0–68.0s | spoken_password | `hunt…er` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 95.0–101.0s | key_on_screen | `MIIE…Ro` | format: private_key_block | ✅ confirmed |
| 150.0–156.0s | key_on_screen | `post…pp` | format: url_with_password | ✅ confirmed |

Participants: no external participants seen.
