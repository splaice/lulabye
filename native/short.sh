#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for sec in 1.5 3 7; do
  ffmpeg -loglevel error -stream_loop -1 -i /usr/share/sounds/alsa/Front_Center.wav -ar 16000 -ac 1 -t "$sec" "$tmp/$sec.wav"
done
python3 blood/timing.py --reference "${1:-./lulabye}" --candidate "${2:-./lulabye-native}" "$tmp"/*.wav
