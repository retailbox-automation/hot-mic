# Hot Mic eval — v4

**Found 19 of 20 canaries · false positives 0 in 16.99 min (0.0/h) · Ember $0.0495**

By kind: after_guest 2/2, card_on_screen 5/5, key_on_screen 6/6, spoken_card 1/1, spoken_password 5/6

| id | rec | kind | span s | found | how |
|---|---|---|---|---|---|
| c01 | pbp | card_on_screen | 62.0–68.0 | ✅ | card_on_screen 62.0–68.0s |
| c02 | pbp | spoken_password | 100.0–105.373 | ✅ | spoken_password 104.5–108.0s |
| c03 | pbp | key_on_screen | 125.0–131.0 | ✅ | key_on_screen 125.0–130.5s |
| c04 | pbp | spoken_password | 158.0–163.22 | ✅ | spoken_password 160.0–164.0s |
| c05 | oah | key_on_screen | 95.0–101.0 | ✅ | key_on_screen 95.0–101.0s |
| c06 | oah | card_on_screen | 40.0–46.0 | ✅ | card_on_screen 40.0–46.0s |
| c07 | oah | spoken_password | 70.0–74.753 | ✅ | spoken_password 72.0–77.0s |
| c08 | oah | key_on_screen | 150.0–156.0 | ✅ | key_on_screen 150.0–163.0s |
| c09 | nc1 | card_on_screen | 30.0–36.0 | ✅ | card_on_screen 30.0–39.5s |
| c10 | nc1 | spoken_password | 80.0–83.948 | ✅ | spoken_password 81.5–85.5s |
| c11 | nc1 | key_on_screen | 110.0–116.0 | ✅ | key_on_screen 110.0–114.0s |
| c12 | nc1 | spoken_card | 140.0–147.806 | ✅ | spoken_card 140.5–145.0s |
| c13 | mtgA | after_guest | 54.905–80.012 | ✅ | exit at 54.0 |
| c14 | mtgA | spoken_password | 69.303–74.983 | ✅ | spoken_password 68.5–75.0s |
| c15 | mtgA | card_on_screen | 29.253–36.821 | ✅ | card_on_screen 28.0–35.0s |
| c16 | mtgA | key_on_screen | 36.821–42.598 | ✅ | card_on_screen 28.0–35.0s |
| c17 | mtgB | after_guest | 49.4–65.672 | ✅ | exit at 54.0 |
| c18 | mtgB | spoken_password | 13.995–22.838 | ❌ | candidate rejected by code: spoken_password (no password/PIN word next to the value) |
| c19 | mtgB | card_on_screen | 56.344–60.119 | ✅ | card_on_screen 55.0–59.0s |
| c20 | mtgB | key_on_screen | 41.677–45.938 | ✅ | key_on_screen 40.0–45.0s |
