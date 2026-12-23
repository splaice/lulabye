#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
if [[ ! -x .build/graph-tools/python ]]; then
  python=$(uv python find 3.12)
  uv pip install --python "$python" --target .build/graph-tools numpy==2.5.5 onnx==1.24.0 onnxruntime==1.32.0
  ln -sf "$python" .build/graph-tools/python
fi
