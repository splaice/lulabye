#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sha256sum -c runtime/models.sha256
if [[ ${1:-} != --reuse-workers ]]; then
  bash npu/build.sh desktop
  bash npu/build.sh
  bash npu/build.sh acoustic
  bash npu/build.sh vad
  bash npu/build.sh partial
  bash runtime/record.sh
  bash runtime/neural.sh
fi
bash runtime/driver.sh
pkgver=$(packaging/version.sh --pkgver)
pkgrel=$(packaging/version.sh --pkgrel)
pkgversion=$(packaging/version.sh --pkgversion)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
runtime="$work/runtime"
mkdir -p dist "$runtime/medium/ctc" "$work/licenses"
bash runtime/stage.sh "$runtime"
cp .build/blood-sdk/{LICENSE,THIRD-PARTY-NOTICES.md,UNICODE-LICENSE.txt} packaging/arch/NOTICE .build/quality/lex/context.*.LICENSE "$work/licenses/"
cp LICENSE "$work/licenses/LULABYE-LICENSE"
cp overlay/FONT-LICENSE.txt "$work/licenses/"
cp runtime/README.md "$work/licenses/RUNTIME.md"
export PKGDEST="$PWD/dist"
cp 71-lulabye-npu.rules "$work/"
tar -cf "$work/runtime.tar" -C "$work" runtime licenses 71-lulabye-npu.rules
hash=$(sha256sum "$work/runtime.tar")
sed -e "s/@PKGVER@/$pkgver/g" -e "s/@PKGREL@/$pkgrel/g" -e "s/@snapshot@/${hash%% *}/g" runtime/PKGBUILD >"$work/PKGBUILD"
cd "$work"
makepkg -f --noconfirm
cd "$PKGDEST"
sha256sum "lulabye-$pkgversion-x86_64.pkg.tar.zst"
