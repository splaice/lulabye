#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
dir=$(mktemp -d "$PWD/.build/recorder.XXXXXX")
trap 'rm -rf "$dir"' EXIT
cp .build/npu-only/*.blood native/package.lock "$dir"
cp preview/record.blood "$dir/route.blood"
export PATH="$PWD/.build/blood-sdk:$PATH"
(cd "$dir" && blood build lulabye.main --release -o ../preview-record)
