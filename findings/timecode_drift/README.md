# Platform finding: speech timecodes drift on long audio

Muse Ember reads the picture of a video with accurate time, but when it is asked *when* a phrase was said
in a long audio clip, its answer runs early, and the error grows with the position in the clip.

`drift_test.mp3` is a synthetic 10-minute recording (`make_audio.sh`, macOS `say` + ffmpeg) with 15 spoken
markers ("Action item alpha", "bravo", …) at known seconds (`markers.json`). `repro.py` asks Ember for the
start of every marker, once on the whole file and once per 90 s sub-clip (step 75 s), and prints the
error per marker. Two runs are saved in `RESULT.json`:

| clip length | markers found | worst error |
|---|---|---|
| whole file (600 s) | 29 of 30 | 322 s early (the last marker) |
| 90 s sub-clips | 30 of 30 | 36 s |

That is why Hot Mic never takes a speech time from a long clip: speech is located by short audio windows
(10 s, step 7 s), so a finding is always placed inside its own 10-second window.

```bash
python3 -m findings.timecode_drift.repro --repeat 2     # needs META_MODEL_API_KEY; well under $0.05
```

Clips are cut by whole MP3 frames (`mp3slice.py`, no re-encoding); tests: `tests/test_findings.py`.
