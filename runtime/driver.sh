#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.build/blood-sdk:$PATH"
mkdir -p .build
(cd runtime/blood && BLOOD_TOOLCHAIN=local blood check && BLOOD_TOOLCHAIN=local blood build lulabye.main --release -o ../../.build/runtime-driver)
