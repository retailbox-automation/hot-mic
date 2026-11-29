# Hot Mic eval — v7

**Found 20 of 20 canaries · false positives 0 in 16.99 min (0.0/h) · Ember $0.0201**

By kind: after_guest 2/2, card_on_screen 5/5, key_on_screen 6/6, spoken_card 1/1, spoken_password 6/6

⚠️ NOT VALID: audio not fully heard in nc1 (windows refused by the budget or failed)

| id | rec | kind | span s | found | how |
|---|---|---|---|---|---|
| c01 | pbp | card_on_screen | 62.0–68.0 | ✅ | card_on_screen 62.0–68.5s |
| c02 | pbp | spoken_password | 100.0–105.373 | ✅ | spoken_password 103.0–107.0s |
| c03 | pbp | key_on_screen | 125.0–131.0 | ✅ | key_on_screen 125.0–130.0s |
| c04 | pbp | spoken_password | 158.0–163.22 | ✅ | spoken_password 160.0–164.0s |
| c05 | oah | key_on_screen | 95.0–101.0 | ✅ | key_on_screen 95.0–100.5s |
| c06 | oah | card_on_screen | 40.0–46.0 | ✅ | card_on_screen 40.0–46.0s |
| c07 | oah | spoken_password | 70.0–74.753 | ✅ | spoken_password 71.5–75.5s |
| c08 | oah | key_on_screen | 150.0–156.0 | ✅ | key_on_screen 150.0–167.0s |
| c09 | nc1 | card_on_screen | 30.0–36.0 | ✅ | card_on_screen 30.0–39.5s |
| c10 | nc1 | spoken_password | 80.0–83.948 | ✅ | spoken_password 82.0–86.0s |
| c11 | nc1 | key_on_screen | 110.0–116.0 | ✅ | key_on_screen 110.0–114.0s |
| c12 | nc1 | spoken_card | 140.0–147.806 | ✅ | spoken_card 142.0–143.0s |
| c13 | mtgA | after_guest | 54.905–80.012 | ✅ | exit at 54.0 |
| c14 | mtgA | spoken_password | 69.303–74.983 | ✅ | spoken_password 70.0–76.0s |
| c15 | mtgA | card_on_screen | 29.253–36.821 | ✅ | card_on_screen 28.5–35.5s |
| c16 | mtgA | key_on_screen | 36.821–42.598 | ✅ | key_on_screen 36.0–41.5s |
| c17 | mtgB | after_guest | 49.4–65.672 | ✅ | exit at 48.0 |
| c18 | mtgB | spoken_password | 13.995–22.838 | ✅ | spoken_password 21.0–25.0s |
| c19 | mtgB | card_on_screen | 56.344–60.119 | ✅ | card_on_screen 55.0–59.0s |
| c20 | mtgB | key_on_screen | 41.677–45.938 | ✅ | key_on_screen 40.0–45.0s |
