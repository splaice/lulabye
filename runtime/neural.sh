#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.build/blood-sdk:$PATH"
dir=$(mktemp -d "$PWD/.build/neural.XXXXXX")
trap 'rm -rf "$dir"' EXIT
cp npu/{package,inference,level_zero}.blood native/{package.lock,files.blood} runtime/electra.blood "$dir/"
(cd "$dir" && blood build lulabye.main --release -o ../direct-electra)
cp .build/npu-src/*.blood quality/graph.blood "$dir/"
mv "$dir/electra.blood" "$dir/electra.source"
# Blood-native candidate packet instrumentation and Medium graph layout.
cp runtime/medium_beam.blood "$dir/beam.blood"
cp runtime/medium_worker.blood "$dir/worker.blood"
(cd "$dir" && blood build lulabye.main --release -o ../runtime-medium)
cp .build/acoustic-src/*.blood "$dir/"
cp runtime/warm.blood "$dir/main.blood"
(cd "$dir" && blood build lulabye.main --release -o ../runtime-warm)
