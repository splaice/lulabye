#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash npu/build.sh acoustic
for name in fastconformer parakeet; do
  target=.build/quality/$name
  mkdir -p "$target"
  cp vocabulary.toml "$target/vocabulary.toml"
  cp .build/quality/acoustic-worker "$target/worker.next"
  mv "$target/worker.next" "$target/worker"
done
