#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.build/blood-sdk:$PATH"
bash npu/headers.sh
out=.build/npu-src
binary=lulabye-npu
if [[ ${1:-} == desktop ]]; then
  out=.build/npu-only
  binary=lulabye-desktop
elif [[ ${1:-} == acoustic ]]; then
  out=.build/acoustic-src
  mkdir -p .build/quality
  binary=.build/quality/acoustic-worker
elif [[ ${1:-} == vad ]]; then
  out=.build/vad-src
  binary=.build/runtime-vad
elif [[ ${1:-} == partial ]]; then
  out=.build/partial-src
  binary=.build/runtime-partial
fi
mkdir -p "$out"
cc -std=c11 -I.build/ze npu/abi.c -o "$out/abi"
"$out/abi" | diff -u npu/abi.expected -
for f in blood/*.blood; do
  case "$f" in *tests.blood|*package.blood) continue;; esac
  sed '/^@export/d' "$f" >"$out/${f##*/}"
done
cp native/{files,audio,tokens,beam,context,shift,denoise,options,profile,worker}.blood native/package.lock npu/{inference,level_zero}.blood "$out/"
if [[ $binary == lulabye-desktop ]]; then
  cp native/{desktop,app,contracts_tests}.blood npu/desktop/*.blood "$out/"
else
  cp npu/{main,package}.blood "$out/"
  if [[ ${1:-} == acoustic ]]; then
    cp quality/graph.blood "$out/"
    cp quality/acoustic.blood "$out/decode.blood"
  elif [[ ${1:-} == vad ]]; then
    cp runtime/vad_worker.blood "$out/main.blood"
    cp native/audio.blood "$out/"
  elif [[ ${1:-} == partial ]]; then
    cp runtime/partial_worker.blood "$out/main.blood"
    cp native/{audio,tokens}.blood "$out/"
    cp quality/graph.blood "$out/"
  else
    cp npu/decode.blood "$out/"
  fi
fi
cd "$out"
blood check
blood lint
blood build lulabye.main --release -o "../../$binary"
