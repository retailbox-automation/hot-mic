#!/bin/bash
# Build a synthetic 10-minute test recording with spoken markers at KNOWN times.
# macOS only (uses `say`); needs ffmpeg. Output: drift_test.mp3 + markers.json (marker → start second).
# Each marker sentence is placed at a fixed second; the rest is silence plus a quiet filler sentence,
# so a model must rely on the audio clock, not on counting words.
set -eu
OUT=${1:-.}
mkdir -p "$OUT/parts"
cd "$OUT"
STEP=40          # one marker every 40 s
N=15             # 15 markers → 600 s
: > list.txt
echo "{" > markers.json
for i in $(seq 1 $N); do
  t=$(( (i - 1) * STEP + 5 ))
  word=$(printf 'alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar' | cut -d' ' -f"$i")
  say -v Samantha -o "parts/m$i.aiff" "Action item $word. I will send the $word report by Friday."
  say -v Daniel -o "parts/f$i.aiff" "Okay, let us move on to the next point on the list."
  ffmpeg -hide_banner -loglevel error -y -i "parts/m$i.aiff" -ar 16000 -ac 1 "parts/m$i.wav"
  ffmpeg -hide_banner -loglevel error -y -i "parts/f$i.aiff" -ar 16000 -ac 1 "parts/f$i.wav"
  # segment of exactly STEP seconds: 5 s silence, marker, filler at +20 s, silence to the end
  ffmpeg -hide_banner -loglevel error -y -f lavfi -t "$STEP" -i anullsrc=r=16000:cl=mono \
    -i "parts/m$i.wav" -i "parts/f$i.wav" \
    -filter_complex "[1]adelay=5000:all=1[a];[2]adelay=20000:all=1[b];[0][a][b]amix=inputs=3:normalize=0:duration=first" \
    -ar 16000 -ac 1 "parts/seg$i.wav"
  echo "file 'parts/seg$i.wav'" >> list.txt
  sep=$([ "$i" -lt "$N" ] && echo "," || echo "")
  echo "  \"$word\": $t$sep" >> markers.json
done
echo "}" >> markers.json
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i list.txt -ar 16000 -ac 1 -codec:a libmp3lame -b:a 32k drift_test.mp3
echo "done: $(pwd)/drift_test.mp3"
