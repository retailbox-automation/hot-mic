# Hot Mic report — awxH.mp4

Verdict: **HOLD — clean copy made** · 185 s reviewed · Ember cost $0.00882

## What was removed

- blur 810x458 at 1106,620 19.5–25.5s (card_on_screen)
- mute 77.0–82.5s (spoken_password)
- blur 1920x42 at 0,674 130.0–136.0s (key_on_screen)
- blur 794x42 at 1124,696 160.0–166.0s (password_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 19.5–25.5s | card_on_screen | `4012…81` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 77.0–82.5s | spoken_password | `Harb…22` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 130.0–136.0s | key_on_screen | `Zq8v…eU` | high-entropy string (32 chars, 5.0 bits/char) next to a key word | ✅ confirmed |
| 160.0–166.0s | password_on_screen | `Indi…58` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: no external participants seen.
