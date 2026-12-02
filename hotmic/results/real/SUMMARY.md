# Hot Mic on real published videos

On Dec 2, 2026 I ran Hot Mic, unchanged, over 13 of my own published demo videos from earlier hackathons, exactly as they are on YouTube. I wrote down which videos to run and how to count before the first model call. Each video was run once, and the first result is the result.

## What this measures, and what it does not

- **It measures** false alarms on real material that nobody prepared for Hot Mic: real screens, real narration, real payment-sandbox and developer UIs. It also measures cost and time per minute of recording.
- **It does not measure** recall. Nothing was planted in these videos and they contain no real secrets, so "found 0" here means "did not raise a false alarm", not "caught everything". Recall is measured on the held-out sets with planted canaries.
- **Scale:** this is 31 minutes, not hundreds of hours. It gives a measured per-minute cost and false-alarm rate on real content. Anything about hours is still that rate multiplied out.

## Result

| | |
|---|---|
| Videos | 13 |
| Recording time | 30.9 min (1,852 s) |
| Hot Mic verdict | CLEAR on all 13 (no send was held) |
| Confirmed findings | **0** |
| False alarms per hour | **0 / h** (0 in 0.51 h; 95 % upper bound ≈ 5.8 / h, small sample) |
| Candidates rejected by code | 1 (below) |
| Listening complete | 13 / 13 (265 ten-second audio windows, 0 failed) |
| Muse Ember calls | 303 |
| Cost | **$0.0814** in total, **$0.0026 per minute** of recording (≈ $0.16 per hour; 31.5 hours at this rate ≈ $4.9) |
| Cached input | 1.1 % of input tokens (every video is different, so little repeats) |
| Time, Hot Mic's own timer | 1,528 s in total, 49.5 s per minute of recording (65–340 s per video) |
| Time, end to end | 2,315 s for the batch, 75 s per minute of recording (66–371 s per video) |

End-to-end time includes waiting in my local job queue, where the ffmpeg steps share a machine with other work. Hot Mic's own timer counts the time the check itself takes.

## Per video

| Video | Length, s | Verdict | Confirmed | Candidates | $ | Calls | Hot Mic timer, s | End to end, s |
|---|---|---|---|---|---|---|---|---|
| [Two Manuals](https://www.youtube.com/watch?v=4e3HCh7xKn4) | 170.6 | clear | 0 | 0 | 0.0075 | 28 | 98.0 | 100 |
| [Counter Check](https://www.youtube.com/watch?v=Amht7W9blaU) ¹ | 157.2 | clear | 0 | 0 | 0.0067 | 26 | 65.2 | 66 |
| [Heard You Say](https://www.youtube.com/watch?v=mhm0qv07MS0) | 152.4 | clear | 0 | 0 | 0.0066 | 25 | 339.5 | 371 |
| [Make It Right](https://www.youtube.com/watch?v=-_I1-EEvbsI) | 113.2 | clear | 0 | 0 | 0.0049 | 18 | 105.6 | 152 |
| [Blast Radius Review](https://www.youtube.com/watch?v=bEO0FlvvwAM) | 101.4 | clear | 0 | 0 | 0.0044 | 17 | 99.0 | 116 |
| [Rehearsal Twin](https://www.youtube.com/watch?v=LU9oyW-zb44) | 162.0 | clear | 0 | 0 | 0.0069 | 26 | 77.6 | 79 |
| [Need-to-Know Room](https://www.youtube.com/watch?v=i-u7XrK-fXg) | 119.3 | clear | 0 | 0 | 0.0053 | 20 | 106.3 | 152 |
| [Line by Line](https://www.youtube.com/watch?v=stZtetLOE2s) ¹ | 142.5 | clear | 0 | 0 | 0.0064 | 23 | 110.3 | 172 |
| [Slop Shield](https://www.youtube.com/watch?v=7_qGG8-SIkY) | 175.6 | clear | 0 | 1 | 0.0082 | 29 | 80.1 | 112 |
| [StepSpotter × OpenCV 5](https://www.youtube.com/watch?v=i219UI-TS5Y) | 212.8 | clear | 0 | 0 | 0.0093 | 34 | 129.8 | 177 |
| [Menu Line Check](https://www.youtube.com/watch?v=C_a6AQ0HK98) ¹ | 110.8 | clear | 0 | 0 | 0.0049 | 18 | 104.9 | 332 |
| [FleetMemory](https://www.youtube.com/watch?v=SDFpU-z9h2w) | 75.5 | clear | 0 | 0 | 0.0033 | 13 | 93.9 | 306 |
| [StepSpotter — Agents for Humans](https://www.youtube.com/watch?v=gHYz2I742yY) | 159.0 | clear | 0 | 0 | 0.0069 | 26 | 118.1 | 180 |

¹ These videos show real documents of my own (such as a car service sheet and a shop estimate), with details hidden in the video. Only these numbers and the link are published; no transcripts, frames or reports.

## The one rejected candidate

Slop Shield, 111.5–118.5 s, `key_on_screen`: a GitLab CI log line where GitLab Runner prints the first 9 characters of the job token, as it always does. The code found no known key format and did not hold the send. A fragment that short is not usable as a key, so this is not a secret and the code was right.

## Things that looked like secrets and were correctly left alone

Masked card endings and PayPal sandbox authorization IDs on payment screens, a sandbox dispute screen with amounts, an environment variable name shown instead of its value (`psql $COCKROACHDB_CLOUD_URL`), a demo script with a decoy env file and a call to an internal API, order numbers and transaction IDs.

## Selection

Before any model call I looked at 16 frames from every candidate video. One was left out because a real person's face is on screen. In the 13 above, the people on screen are drawings or illustrated avatars.
