#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
out=$root/.build/native
mkdir -p "$out"
export PATH="$root/.build/blood-sdk:$root/.build/build-tools/bin:$PATH"
blood --version | grep '^blood 0\.0\.19 '
command -v patchelf >/dev/null || { echo 'Run just blood-build-tools first' >&2; exit 1; }
for f in blood/*.blood; do
  case $f in *tests.blood|*package.blood) continue;; esac
  sed '/^@export/d' "$f" >"$out/${f##*/}"
done
cp native/*.blood native/package.lock "$out/"
cd "$out"
export LIBRARY_PATH="$root/sdk/runtime/lib/intel64"
export LD_LIBRARY_PATH="$LIBRARY_PATH:$root/sdk/runtime/3rdparty/tbb/lib"
blood check
blood lint
blood build lulabye.main --release -o worker
patchelf --force-rpath --set-rpath '$ORIGIN/sdk/runtime/lib/intel64:$ORIGIN/sdk/runtime/3rdparty/tbb/lib' worker
mv worker "$root/lulabye-native"
