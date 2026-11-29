# Hot Mic report — awxH.mp4

Verdict: **HOLD — clean copy made** · 185 s reviewed · Ember cost $0.00889

## What was removed

- blur 698x184 at 1196,722 20.0–26.5s (card_on_screen)
- mute 76.0–82.5s (spoken_password)
- blur 1678x42 at 236,686 130.0–136.0s (key_on_screen)
- blur 794x42 at 1124,740 160.0–166.0s (password_on_screen)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 20.0–26.5s | card_on_screen | `4012…81` | Luhn-valid visa number (16 digits) | ✅ confirmed |
| 76.0–82.5s | spoken_password | `Harb…22` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 130.0–136.0s | key_on_screen | `Zq8v…eU` | high-entropy string (32 chars, 5.0 bits/char) next to a key word | ✅ confirmed |
| 160.0–166.0s | password_on_screen | `Indi…58` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: no external participants seen.
