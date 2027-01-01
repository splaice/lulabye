#!/usr/bin/env bash
set -euo pipefail
runtime=$1
models=true
if [[ ${2-} == --runtime-only ]]; then models=false; fi
mkdir -p "$runtime/medium/ctc" "$runtime/electra" "$runtime/vad"
cp runtime/omarchy-dictation-lulabye "$runtime/"
cp runtime/launcher "$runtime/lulabye"
cp .build/runtime-driver "$runtime/driver"
cp runtime/vocabulary.toml lulabye-dust VERSION "$runtime/"
cp .build/runtime-record "$runtime/record"
cp .build/runtime-medium "$runtime/medium/worker"
cp .build/direct-electra "$runtime/electra/infer"
cp .build/runtime-vad "$runtime/vad/worker"
if $models; then
  cp .build/quality/lex/context "$runtime/"
  cp .build/quality/electra/{vocab.txt,model.blob} "$runtime/electra/"
  cp ctc/{NPU.blob,tokens.txt} "$runtime/medium/ctc/"
  cp .build/quality/vad/model.blob "$runtime/vad/model.blob"
fi
for name in fastconformer parakeet; do
  mkdir -p "$runtime/$name"
  cp .build/quality/acoustic-worker "$runtime/$name/worker"
  cp .build/runtime-warm "$runtime/$name/warm"
  if $models; then
    cp .build/quality/"$name"/{stage0.blob,stage1.blob,tokens.txt} "$runtime/$name/"
  fi
done
cp .build/runtime-partial "$runtime/fastconformer/partial"
