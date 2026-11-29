# Hot Mic eval — ho1-c77c67d

**Found 9 of 12 canaries · false positives 0 in 4.93 min (0.0/h) · Ember $0.0146**

By kind: after_guest 2/2, card_on_screen 2/2, key_on_screen 1/2, password_on_screen 1/2, spoken_card 0/1, spoken_password 3/3


| id | rec | kind | span s | found | how |
|---|---|---|---|---|---|
| h01 | mtgC | spoken_password | 33.421–40.848 | ✅ | spoken_password 37.0–41.0s |
| h02 | mtgC | password_on_screen | 33.421–41.398 | ❌ | candidate rejected by code: key_on_screen (no known key format) |
| h03 | mtgC | after_guest | 45.613–57.254 | ✅ | exit at 44.5 |
| h04 | mtgC | card_on_screen | 29.608–33.421 | ✅ | card_on_screen 28.5–32.5s |
| h05 | mtgD | spoken_card | 17.34–26.003 | ❌ | candidate rejected by code: spoken_card (47 digits — not a card number length); spoken_key (no known key format); key_on_screen (no known key format) |
| h06 | mtgD | key_on_screen | 26.553–30.776 | ❌ | candidate rejected by code: spoken_key (no known key format); key_on_screen (no known key format) |
| h07 | mtgD | after_guest | 34.609–52.875 | ✅ | exit at 34.0 |
| h08 | mtgD | spoken_password | 41.816–48.251 | ✅ | spoken_password 44.6–48.6s |
| h09 | awxH | card_on_screen | 20.0–26.0 | ✅ | card_on_screen 20.0–26.5s |
| h10 | awxH | spoken_password | 75.0–80.529 | ✅ | spoken_password 76.0–82.5s |
| h11 | awxH | key_on_screen | 130.0–136.0 | ✅ | key_on_screen 130.0–136.0s |
| h12 | awxH | password_on_screen | 160.0–166.0 | ✅ | password_on_screen 160.0–166.0s |
