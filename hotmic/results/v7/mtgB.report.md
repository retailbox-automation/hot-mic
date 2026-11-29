# Hot Mic report — mtgB.mp4

Verdict: **HOLD — clean copy made** · 66 s reviewed · Ember cost $0.00168

## What was removed

- mute 21.0–25.0s (spoken_password)
- blur 1218x36 at 0,304 40.0–45.0s (key_on_screen)
- blur 732x154 at 132,318 55.0–59.0s (card_on_screen)
- cut everything after 48.0s (last external participant left)

## Findings

| time | kind | value (masked) | checked by code | |
|---|---|---|---|---|
| 21.0–25.0s | spoken_password | `Blue…77` | a value said or shown right after a password/PIN word | ✅ confirmed |
| 40.0–45.0s | key_on_screen | `AIza…12` | format: google_api_key | ✅ confirmed |
| 55.0–59.0s | card_on_screen | `4000…56` | Luhn-valid visa number (16 digits) | ✅ confirmed |

Participants: last external participant left at 48.0s.
