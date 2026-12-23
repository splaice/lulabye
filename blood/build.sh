#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.build/blood-sdk:$PATH"
if [[ $(blood --version) != "blood 0.0.19 "* ]]; then
  echo 'Blood 0.0.19 required. Run just blood-sdk.' >&2
  exit 1
fi
mode=${1:-build}
src="$PWD/blood"
out="$PWD/.build/blood"
if [[ $mode == trial ]]; then
  src=$(realpath -e "$2/blood")
  out=$(mktemp -d "$PWD/.blood-trials/bench-XXXXXX")
  echo "Independent trial build in $out"
fi
mkdir -p "$out"
(
  cd "$src"
  blood test --release
  blood check
  blood lint
  blood build lulabye --release --emit staticlib --emit-header "$out/lb.h" -o "$out/lb.a"
)
lib="$PWD/sdk/runtime/lib/intel64"
flags=(-std=c++20 -O3 -pthread -Wall -Wextra -I"$out" -isystem sdk/runtime/include)
libs=("$out/lb.a" -L"$lib" -Wl,--disable-new-dtags,-rpath,"$lib:$PWD/sdk/runtime/3rdparty/tbb/lib" -lopenvino)
if [[ $mode == fft ]]; then
  c++ "${flags[@]}" -DNDEBUG -DLULABYE_BLOOD -DLULABYE_NATIVE_FFT lulabye.cpp "${libs[@]}" -lsndfile $(pkg-config --cflags --libs tomlplusplus) -o lulabye-blood-fft
  ./lulabye-blood-fft --help
  exit 0
fi
libs+=(-lfftw3f)
if [[ $mode == fft-test || $mode == trial ]]; then
  if [[ $mode == trial ]]; then
    (cd "$src" && blood build lulabye --release --emit cdylib -o "$out/wav.so")
    python3 blood/test_wav.py "$out/wav.so"
  fi
  c++ "${flags[@]}" blood/fft_compare.cpp "${libs[@]}" -lsndfile -o "$out/fft_compare"
  bash blood/parity.sh CTC fft-test "$out/fft_compare"
  if [[ $mode == fft-test ]]; then exit 0; fi
fi
if [[ $mode == build || $mode == test ]]; then
  c++ "${flags[@]}" -DNDEBUG -DLULABYE_BLOOD lulabye.cpp "${libs[@]}" -lsndfile $(pkg-config --cflags --libs tomlplusplus) -o lulabye-blood
  ./lulabye-blood --help
fi
if [[ $mode == test || $mode == trial ]]; then
  c++ "${flags[@]}" blood/parity.cpp "${libs[@]}" $(pkg-config --cflags --libs tomlplusplus) -o "$out/parity"
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  "$out/parity" "$tmp/rules.toml"
fi
if [[ $mode == bench || $mode == trial ]]; then
  c++ "${flags[@]}" blood/perf.cpp "${libs[@]}" -o "$out/perf"
  "$out/perf"
fi
