#!/usr/bin/env bash
set -euo pipefail
mkdir -p .build/ze
cd .build/ze
fetch() {
    if ! echo "$2  $1" | sha256sum --check --status 2>/dev/null; then
        curl -fsSL "$3/$1" -o "$1.tmp"
        echo "$2  $1.tmp" | sha256sum --check
        mv "$1.tmp" "$1"
    fi
}
graph=https://raw.githubusercontent.com/intel/level-zero-npu-extensions/017d962e01f49855d612922e092dbbcb77030f8c
fetch ze_api.h 91735cf4add345459ea48ddd3db60c87d3febf561699ae58945cb92173755c9b https://raw.githubusercontent.com/oneapi-src/level-zero/v1.34.0/include
fetch ze_graph_ext.h 37f5f652c7bf02f054762482b3223c93addd97bc55a39cd1eec06fd7518b4270 "$graph"
fetch ze_graph_profiling_ext.h 1506dd8761584166902877da4ab7ef58aea16c87e5b765b889829f236aba0003 "$graph"
