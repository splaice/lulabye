#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sha256sum -c preview/models.sha256
if [[ ${1:-} != --reuse-workers ]]; then
  bash npu/build.sh desktop
  bash npu/build.sh
  bash npu/build.sh acoustic
  bash preview/record.sh
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
runtime="$work/runtime"
mkdir -p dist "$runtime/medium/ctc" "$work/licenses"
cp preview/{prose.py,lulabye-preview,vocabulary.toml} quality/voting.py lulabye-dust .build/quality/lex/context "$runtime/"
cp .build/preview-record "$runtime/record"
cp lulabye-npu "$runtime/medium/worker"
cp ctc/{NPU.blob,tokens.txt} "$runtime/medium/ctc/"
for name in fastconformer parakeet; do
  mkdir "$runtime/$name"
  cp .build/quality/acoustic-worker "$runtime/$name/worker"
  cp .build/quality/"$name"/{stage0.blob,stage1.blob,tokens.txt} "$runtime/$name/"
done
cp .build/blood-sdk/{LICENSE,THIRD-PARTY-NOTICES.md,UNICODE-LICENSE.txt} packaging/arch/NOTICE .build/quality/lex/context.*.LICENSE "$work/licenses/"
cp preview/README.md "$work/licenses/PREVIEW.md"
export PKGDEST="$PWD/dist"
tar -cf "$work/preview.tar" -C "$work" runtime licenses
hash=$(sha256sum "$work/preview.tar")
sed "s/@snapshot@/${hash%% *}/" preview/PKGBUILD >"$work/PKGBUILD"
cd "$work"
makepkg -f --noconfirm
cd "$PKGDEST"
sha256sum lulabye-preview-*.pkg.tar.zst
