#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=.build/blood-scores
mkdir -p "$out"
cp native/{files.blood,package.lock} npu/{package,inference,level_zero,score_test}.blood "$out/"
mv "$out/score_test.blood" "$out/main.blood"
(cd "$out" && ../blood-sdk/blood build lulabye.main --release -o compare)
.build/npu-scores > "$out/expected"
"$out/compare" "${1:-ctc/NPU.blob}" > "$out/actual"
test "$(stat -c%s "$out/expected")" = 3091400
cmp "$out/expected" "$out/actual"
echo '772850 valid Blood scores matched OpenVINO bit for bit'
