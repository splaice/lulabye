#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=0.0.28
checksum=6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b
if [[ -x .build/blood-sdk/blood ]] && .build/blood-sdk/blood --version | grep -q "^blood $version "; then
  exit 0
fi
mkdir -p .build
rm -rf .build/blood-sdk
tmp=$(mktemp -d .build/download-XXXXXX)
trap 'rm -rf "$tmp"' EXIT
archive=blood-$version-linux-x86_64.tar.gz
curl -fsSL --retry 2 "https://github.com/anomalyco/blood/releases/download/v$version/$archive" -o "$tmp/$archive"
echo "$checksum  $tmp/$archive" | sha256sum -c -
mkdir "$tmp/sdk"
tar xzf "$tmp/$archive" -C "$tmp/sdk"
"$tmp/sdk/blood" --version
mv -T "$tmp/sdk" .build/blood-sdk
