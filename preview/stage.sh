#!/usr/bin/env bash
set -euo pipefail
runtime=$1
models=true
if [[ ${2-} == --runtime-only ]]; then models=false; fi
mkdir -p "$runtime/medium/ctc" "$runtime/electra"
cp preview/omarchy-dictation-lulabye-preview "$runtime/"
cp preview/launcher "$runtime/lulabye-preview"
cp preview/lulabye-preview "$runtime/driver"
cp preview/{prose.py,vocabulary.toml} quality/{voting,electra_runtime}.py lulabye-dust "$runtime/"
cp .build/preview-record "$runtime/record"
cp .build/preview-medium "$runtime/medium/worker"
cp .build/direct-electra "$runtime/electra/infer"
if $models; then
  cp .build/quality/lex/context "$runtime/"
  cp .build/quality/electra/{vocab.txt,model.blob} "$runtime/electra/"
  cp ctc/{NPU.blob,tokens.txt} "$runtime/medium/ctc/"
fi
for name in fastconformer parakeet; do
  mkdir -p "$runtime/$name"
  cp .build/quality/acoustic-worker "$runtime/$name/worker"
  cp .build/preview-warm "$runtime/$name/warm"
  if $models; then
    cp .build/quality/"$name"/{stage0.blob,stage1.blob,tokens.txt} "$runtime/$name/"
  fi
done
# The isolated driver reads these caches with -B. Checked hashes ensure
# that editing a staged module never leaves a stale executable behind.
python -m compileall -q --invalidation-mode checked-hash -s "$runtime" "$runtime"
