# Where the model's box sits relative to the value (on-screen findings, v10 findings of the 8 held recordings + demo runs)

Original frame in the middle of each finding; value rows = tesseract word boxes of the value. Used to set `mask.BOX_UP` (margin above the box) = 0.15 ≥ the largest (need + 4 px) / box height. Three values were not read by OCR (marked).

| run | kind | frame h | model box top–bottom px | value ink top–bottom px (OCR) | box top below value top, px | (that + 4 px) / box height |
|---|---|---|---|---|---|---|
| mtgA | card_on_screen | 720 | 324.0–345.6 | 339–360 | -15.0 | -0.509 |
| mtgA | key_on_screen | 720 | 216.0–237.6 | 219–237 | -3.0 | 0.046 |
| mtgA | key_on_screen | 720 | 259.2–280.8 | 287–307 | -27.8 | -1.102 |
| mtgB | key_on_screen | 720 | 288.0–316.8 | not read by OCR | — | — |
| mtgB | card_on_screen | 720 | 324.0–360.0 | 339–360 | -15.0 | -0.306 |
| nc1 | card_on_screen | 1080 | 691.2–723.6 | 749–770 | -57.8 | -1.660 |
| nc1 | key_on_screen | 1080 | 923.4–1020.6 | 868–887 | 55.4 | 0.611 (value line lies above this box, inside the other box of the same token: excluded) |
| nc1 | key_on_screen | 1080 | 756.0–912.6 | not read by OCR | — | — |
| oah | card_on_screen | 1080 | 145.8–178.2 | 230–250 | -84.2 | -2.475 |
| oah | key_on_screen | 1080 | 588.6–815.4 | 697–745 | -108.4 | -0.460 |
| oah | key_on_screen | 1080 | 675.0–864.0 | 810–836 | -135.0 | -0.693 |
| pbp | card_on_screen | 1080 | 699.8–783.0 | 710–730 | -10.2 | -0.075 |
| pbp | key_on_screen | 1080 | 734.4–820.8 | 733–749 | 1.4 | 0.063 |
| pbp | key_on_screen | 1080 | 766.8–820.8 | 763–782 | 3.8 | 0.144 |
| awxH | card_on_screen | 1080 | 664.2–955.8 | 789–810 | -124.8 | -0.414 |
| awxH | key_on_screen | 1080 | 680.4–712.8 | not read by OCR | — | — |
| awxH | password_on_screen | 1080 | 702.0–734.4 | 734–756 | -32.0 | -0.864 |
| mtgC | card_on_screen | 720 | 284.4–334.8 | 299–320 | -14.6 | -0.210 |
| mtgC | password_on_screen | 720 | 262.8–309.6 | 287–310 | -24.2 | -0.432 |
| mtgD | key_on_screen | 720 | 252.0–273.6 | 253–271 | -1.0 | 0.139 |
| demo-run | card_on_screen | 720 | 280.8–331.2 | 299–320 | -18.2 | -0.282 |
| demo-run | password_on_screen | 720 | 273.6–302.4 | 287–310 | -13.4 | -0.326 |
| demo-run-stress | card_on_screen | 720 | 284.4–334.8 | 299–320 | -14.6 | -0.210 |
| demo-run-stress | password_on_screen | 720 | 273.6–309.6 | 287–310 | -13.4 | -0.261 |

Max: 0.144 (pbp, key_on_screen)
