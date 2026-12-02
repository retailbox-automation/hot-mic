# Recordings used by the evaluation

**In this folder** — the staged meetings, small enough to commit (TTS voices, made-up people and companies,
synthetic secrets; built by `python -m hotmic.corpus.build`). `python -m hotmic.evaluate run --set <set> --tag <tag>`
finds them here and runs ffmpeg locally; the recordings listed below are skipped and left out of the score.

| set | file | length | ground truth |
|---|---|---|---|
| dev | `dev/mtgA.mp4`, `dev/mtgB.mp4` | 80.0 s, 65.7 s | `../canaries.json` |
| holdout (ho1) | `holdout/mtgC.mp4`, `holdout/mtgD.mp4` | 57.3 s, 52.9 s | `../holdout/canaries.json` |
| ho2 | `ho2/mtgE.mp4`, `ho2/mtgF.mp4` | 69.0 s, 64.2 s | `../ho2/canaries.json` |

**Not in this folder** — recordings that are too large to commit. They are built by `build.py` from the source
videos on my channel (synthetic canaries drawn on top and spoken over the narration; nb2 and awx are used as they
are, as clean controls with no canaries):

| recording | set | source video |
|---|---|---|
| pbp | dev | https://www.youtube.com/watch?v=raPq3_OfjeA |
| oah | dev | https://www.youtube.com/watch?v=YdO_G3ogGzs |
| nc1 | dev | https://www.youtube.com/watch?v=5K6B22zD5bs |
| nb2 (clean control) | dev | https://www.youtube.com/watch?v=JFwXhn1dC90 |
| awx (clean control), awxH | dev, holdout | https://www.youtube.com/watch?v=Jfk6DOgNNbY |
| ataH | ho2 | https://www.youtube.com/watch?v=Ik2f3wC8_5c |

To rebuild them: download the source video to `media/hotmic/src/<name>.mp4` next to the repo, then
`python -m hotmic.corpus.build all` (add `--set holdout` or `--set ho2`).
