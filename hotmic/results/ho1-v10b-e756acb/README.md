# ho1-v10b-e756acb

Detection reused from `ho1-v10-38cbe33` (same findings, same score: see SCORE.md there). This folder re-makes only the clean copies and their re-check with code e756acb (blur margins: 15 % of the box height above, 60 % below (from one text line for a key box over several lines), card form, line below for one-line key and password boxes; see `hotmic/mask.py`, `hotmic/results/box-offsets.md`).


Masks made by this code: none. Masks kept from an earlier run of the same day: awxH, mtgD (run `ho1-v10b-97af334`), mtgC (run `ho1-v10b-12afd0b`); their blur boxes, times and mutes are identical under this code (compared box by box before the run). Earlier runs of the chain 97af334 → 12afd0b → e756acb are not kept here.
