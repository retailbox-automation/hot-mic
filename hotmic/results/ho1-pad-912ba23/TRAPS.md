# On-screen traps under a blur: v10b-e756acb vs pad-912ba23

Both runs use the same findings; only the mask differs (pad-912ba23 starts a screen blur at the screen change inside the one-second margin, never after the model's time). No Ember calls; measured from the mask files in this folder and in `ho1-v10b-e756acb/`, `pad-912ba23/`, `v10b-e756acb/`.

Measure, per trap: a trap is touched if a blur covers it while it is on screen. Seconds per touched trap = min(blur end, trap leaves the screen) − blur start.

| recording | v10b: traps on screen during a blur → touched | pad: same | seconds per touched trap, v10b → pad |
|---|---|---|---|
| pbp | 0 of 0 | 0 of 0 | — |
| nc1 | 0 of 0 | 0 of 0 | — |
| oah | 0 of 0 | 0 of 0 | — |
| mtgC | 0 of 0 | 0 of 0 | — |
| mtgD | 2 of 3 | 2 of 3 | 1.3–1.4 s → 0.3–0.4 s |

mtgD: the key blur starts at 24.0 s (v10b) and 25.0 s (pad, the model's time); the invoice screen changes to the key screen between the 25.3 s and 25.4 s samples of the screen-change detector. Touched: "Account ending •••• 2210" and the INV-2304 line; on screen and untouched: the INV-2291 line. Frames every 0.25 s at 25.0 s and 25.25 s show both touched lines under the pad blur.

The three-frames-per-blur OCR frame check used for `v10b-e756acb/COLLATERAL.md` (start + 0.3 s, middle, end − 0.3 s) gives pad "0 of 0" on mtgD, because its first frame (25.3 s) already shows the key screen; the 0.25 s frames are the reason this table says 2 of 3. pbp has one trap (a card-ending line), not on screen during a blur; nc1, oah and mtgC have no traps listed, so 0 of 0 there is by construction.
