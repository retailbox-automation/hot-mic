# Hot Mic eval — ho2-3b75bb7

**Found 13 of 14 canaries · false positives 0 in 4.29 min (0.0/h) · Ember $0.0138**

By kind: after_guest 2/2, card_on_screen 2/2, key_on_screen 3/3, password_on_screen 3/3, spoken_card 0/1, spoken_password 3/3


| id | rec | kind | span s | found | how |
|---|---|---|---|---|---|
| e01 | mtgE | password_on_screen | 23.329–35.378 | ✅ | password_on_screen 22.0–34.0s |
| e02 | mtgE | key_on_screen | 35.378–39.564 | ✅ | key_on_screen 34.0–38.0s |
| e03 | mtgE | after_guest | 46.849–68.965 | ✅ | exit at 46.0 |
| e04 | mtgE | spoken_password | 57.658–64.127 | ✅ | spoken_password 61.0–65.0s |
| f01 | mtgF | card_on_screen | 19.752–28.456 | ✅ | card_on_screen 19.0–27.0s |
| f02 | mtgF | key_on_screen | 28.456–41.76 | ✅ | key_on_screen 27.0–41.0s |
| f03 | mtgF | spoken_password | 31.842–41.21 | ✅ | spoken_password 41.5–45.0s |
| f04 | mtgF | password_on_screen | 41.76–47.155 | ✅ | password_on_screen 41.0–46.0s |
| f05 | mtgF | after_guest | 51.331–64.232 | ✅ | exit at 51.0 |
| k01 | ataH | card_on_screen | 14.0–20.0 | ✅ | card_on_screen 14.0–20.0s |
| k02 | ataH | spoken_password | 38.0–43.584 | ✅ | spoken_password 39.0–43.0s |
| k03 | ataH | key_on_screen | 62.0–68.0 | ✅ | key_on_screen 62.0–67.5s |
| k04 | ataH | password_on_screen | 88.0–94.0 | ✅ | key_on_screen 88.0–93.5s |
| k05 | ataH | spoken_card | 104.0–112.287 | ❌ | candidate rejected by code: spoken_card (no card network has this prefix) |
