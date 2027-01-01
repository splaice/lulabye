#!/usr/bin/env bash
# Run after just workers. Stage a fresh runtime, never the local model package.
set -euo pipefail
cd "$(dirname "$0")/../.."
name=$(packaging/version.sh --archive)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
bundle="$work/$name"
mkdir -p "$bundle"/{tools,runtime/licenses} dist
cp LICENSE "$bundle/"
bash runtime/stage.sh "$bundle/runtime" --runtime-only
cp .build/blood-sdk/{LICENSE,THIRD-PARTY-NOTICES.md,UNICODE-LICENSE.txt} \
   "$bundle/runtime/licenses/"
cp packaging/github/NOTICE overlay/FONT-LICENSE.txt "$bundle/runtime/licenses/"
cp 71-lulabye-npu.rules packaging/github/install.sh "$bundle/"
cp packaging/github/{models,model_manifest}.py quality/{acoustic_graph,electra_graph,context,lexicon}.py "$bundle/tools/"
if find "$bundle" \( -type l -o -name '*.blob' -o -name '*.onnx' -o -name '*.msgpack' -o -name context -o -name vocab.txt -o -name tokens.txt \) -print | grep .; then
  echo 'Refusing to publish model artifacts or symlinks' >&2
  exit 1
fi
tar -C "$work" --owner=0 --group=0 --numeric-owner --sort=name -czf "dist/$name.tar.gz" "$name"
(cd dist && sha256sum "$name.tar.gz" > "$name.tar.gz.sha256")
