#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
device=${1:-CTC}
case "$device" in CTC) ;; *) exit 2;; esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export LULABYE_CONFIG="$PWD/vocabulary.toml"
unset DBUS_SESSION_BUS_ADDRESS LULABYE_CHECK_BUDGET
printf "file '/usr/share/sounds/alsa/%s.wav'\n" Front_Left Rear_Center Front_Right Side_Left Front_Center >"$tmp/list"
ffmpeg -loglevel error -f concat -safe 0 -i "$tmp/list" -ar 16000 -ac 1 "$tmp/speech.wav"
if [[ ${2:-} == fft-test ]]; then
  "$3" "$tmp/speech.wav"
  exit 0
fi
ffmpeg -loglevel error -stream_loop -1 -i "$tmp/speech.wav" -t 120 "$tmp/long.wav"
case ${2:-} in
  installed-timing)
    (cd dist && sha256sum -c ROLLBACK-SHA256SUMS)
    bsdtar -xf dist/lulabye-0.1.0-1-x86_64.pkg.tar.zst -C "$tmp"
    python3 blood/timing.py --reference "$tmp/usr/bin/lulabye" --candidate /usr/bin/lulabye "$tmp/speech.wav" "$tmp/long.wav"
    exit 0 ;;
  native-timing)
    python3 blood/timing.py --reference ./lulabye --candidate ./lulabye-native "$tmp/speech.wav" "$tmp/long.wav"
    exit 0 ;;
  fft-timing)
    python3 blood/timing.py --reference ./lulabye-blood --candidate ./lulabye-blood-fft "$tmp/speech.wav" "$tmp/long.wav"
    exit 0 ;;
  native) worker=./lulabye-native ;;
  fft) worker=./lulabye-blood-fft ;;
  *) worker=./lulabye-blood ;;
esac
if [[ ${2:-} == timing ]]; then
  python3 blood/timing.py "$tmp/speech.wav" "$tmp/long.wav"
  exit 0
fi
if [[ ${2:-} != fft && ${2:-} != native ]]; then
  ffmpeg -loglevel error -i "$tmp/speech.wav" -f f32le "$tmp/speech.raw"
  .build/blood/parity --speech "$tmp/speech.raw"
fi
compare() {
  ./lulabye file "$@" --device "$device" >"$tmp/reference"
  "$worker" file "$@" --device "$device" >"$tmp/candidate"
  test -s "$tmp/reference"
  cmp "$tmp/reference" "$tmp/candidate"
}
compare "$tmp/speech.wav" --raw
grep -Eiq 'front.*left.*rear.*cent(er|re).*front.*right.*side.*left.*front.*cent(er|re)' "$tmp/candidate"
compare "$tmp/speech.wav"
cat "$tmp/candidate"
# Verify the full config path and raw bypass with a synthetic replacement.
export LULABYE_CONFIG="$tmp/test.toml"
printf '%s\n' '[replacements]' '"front left" = "phaseSix"' >"$LULABYE_CONFIG"
compare "$tmp/speech.wav"
grep -q 'phaseSix' "$tmp/candidate"
printf '%s\n' '[replacements]' '"front" = ""' >"$LULABYE_CONFIG"
compare "$tmp/speech.wav" --raw
for binary in ./lulabye "$worker"; do
  status=0
  "$binary" file "$tmp/speech.wav" --device "$device" >"$tmp/invalid" 2>"$tmp/error" || status=$?
  [[ $status == 1 && ! -s "$tmp/invalid" ]]
  grep -q 'single-line vocabulary' "$tmp/error"
done
export LULABYE_CONFIG="$PWD/vocabulary.toml"
if [[ $device == CTC ]]; then export LULABYE_CHECK_BUDGET=1; fi
compare "$tmp/long.wav" --raw
compare "$tmp/long.wav"
echo "$device transcripts match including 120 seconds"
