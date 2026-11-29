# Hot Mic report — oah.mp4

Verdict: **HOLD — clean copy made** · 191 s reviewed · Ember cost $0.00900

## What was removed

- blur 722x48 at 1164,140 40.0–46.0s (card_on_screen)
- mute 72.0–77.0s (spoken_password)
- blur 830x308 at 1088,546 95.0–101.0s (key_on_screen)
- blur 1252x48 at 0,744 150.0–163.0s (key_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 40.0–46.0s | card_on_screen | `5555…44` | Luhn-valid mastercard number (16 digits) | ✅ confirmed |
| 72.0–77.0s | spoken_password | `hunt…er` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 95.0–101.0s | key_on_screen | `----…--` | format: private_key_block | ✅ confirmed |
| 150.0–163.0s | key_on_screen | `DATA…pp` | format: url_with_password | ✅ confirmed |

Participants: no external participants seen.
