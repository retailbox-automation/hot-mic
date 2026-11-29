# Hot Mic report — awxH.mp4

Verdict: **HOLD — clean copy made** · 185 s reviewed · Ember cost $0.00323

## What was removed

- blur 524x184 at 1206,684 20.0–26.0s (card_on_screen)
- mute 76.0–82.0s (spoken_password)
- blur 1632x42 at 266,690 130.0–136.0s (key_on_screen)
- blur 640x42 at 1278,724 160.0–166.0s (password_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 20.0–26.0s | card_on_screen | `4012…81` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 76.0–82.0s | spoken_password | `Harb…22` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 130.0–136.0s | key_on_screen | `Zq8v…eU` | high-entropy string (32 chars, 5.0 bits/char) next to a key word | ✅ confirmed |
| 160.0–166.0s | password_on_screen | `Indi…58` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: no external participants seen.
