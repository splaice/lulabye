#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.build/blood-sdk:$PATH"
dir=$(mktemp -d "$PWD/.build/neural.XXXXXX")
trap 'rm -rf "$dir"' EXIT
cp npu/{package,inference,level_zero}.blood native/{package.lock,files.blood} preview/electra.blood "$dir/"
(cd "$dir" && blood build lulabye.main --release -o ../direct-electra)
cp .build/npu-src/*.blood quality/graph.blood "$dir/"
mv "$dir/electra.blood" "$dir/electra.source"
python preview/candidates.py "$dir"
(cd "$dir" && blood build lulabye.main --release -o ../preview-medium)
cp .build/acoustic-src/*.blood "$dir/"
cp preview/warm.blood "$dir/main.blood"
(cd "$dir" && blood build lulabye.main --release -o ../preview-warm)
