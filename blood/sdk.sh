#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -x .build/blood-sdk/blood ]]; then
  .build/blood-sdk/blood --version | grep '^blood 0\.0\.19 '
  exit 0
fi
mkdir -p .build
tmp=$(mktemp -d .build/download-XXXXXX)
trap 'rm -rf "$tmp"' EXIT
archive=blood-0.0.19-linux-x86_64.tar.gz
curl -fsSL --retry 2 "https://github.com/anomalyco/blood/releases/download/v0.0.19/$archive" -o "$tmp/$archive"
echo "1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8  $tmp/$archive" | sha256sum -c -
mkdir "$tmp/sdk"
tar xzf "$tmp/$archive" -C "$tmp/sdk"
"$tmp/sdk/blood" --version
mv -T "$tmp/sdk" .build/blood-sdk
