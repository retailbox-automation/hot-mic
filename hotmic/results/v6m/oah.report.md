# Hot Mic report — oah.mp4

Verdict: **HOLD — clean copy made** · 191 s reviewed · Ember cost $0.00362

## What was removed

- blur 698x184 at 1186,132 40.0–45.5s (card_on_screen)
- mute 72.0–76.0s (spoken_password)
- blur 830x364 at 1088,572 95.0–100.5s (key_on_screen)
- blur 1266x182 at 0,734 150.0–156.5s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 40.0–45.5s | card_on_screen | `5555…44` | Luhn-valid mastercard number (16 digits) | ✅ confirmed |
| 72.0–76.0s | spoken_password | `hunt…er` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 95.0–100.5s | key_on_screen | `----…--` | format: private_key_block | ✅ confirmed |
| 150.0–156.5s | key_on_screen | `post…pp` | format: url_with_password | ✅ confirmed |

Participants: no external participants seen.
