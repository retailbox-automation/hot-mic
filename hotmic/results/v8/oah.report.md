# Hot Mic report — oah.mp4

Verdict: **HOLD — clean copy made** · 191 s reviewed · Ember cost $0.00318

## What was removed

- blur 598x184 at 1254,154 40.0–46.0s (card_on_screen)
- mute 72.0–76.0s (spoken_password)
- blur 830x266 at 1088,552 95.0–101.0s (key_on_screen)
- blur 1920x210 at 0,650 150.0–168.0s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 40.0–46.0s | card_on_screen | `5555…44` | Luhn-valid mastercard number (16 digits) | ✅ confirmed |
| 72.0–76.0s | spoken_password | `hunt…er` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 95.0–101.0s | key_on_screen | `----…--` | format: private_key_block | ✅ confirmed |
| 150.0–168.0s | key_on_screen | `post…pp` | format: url_with_password | ✅ confirmed |

Participants: no external participants seen.
