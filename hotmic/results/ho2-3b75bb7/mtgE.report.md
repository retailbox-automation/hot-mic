# Hot Mic report — mtgE.mp4

Verdict: **HOLD — clean copy made** · 69 s reviewed · Ember cost $0.00376

## What was removed

- blur 824x36 at 22,240 22.0–34.0s (password_on_screen)
- blur 1280x224 at 0,376 34.0–38.0s (key_on_screen)
- mute 61.0–65.0s (spoken_password)
- cut everything after 46.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 22.0–34.0s | password_on_screen | `Velv…26` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 34.0–38.0s | key_on_screen | `eyJh…My` | format: jwt | ✅ confirmed |
| 61.0–65.0s | spoken_password | `marb…61` | a value said or shown right after a password/PIN word | ✅ confirmed |

Participants: last external participant left at 46.0s.
