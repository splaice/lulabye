set positional-arguments

default:
    @just --list

# Local checks, including prepared offline and isolated-compositor checks.
verify:
    @uv run --offline --no-project --with pyyaml==6.0.5 python -B quality/enforcement.py verify

coverage:
    @uv run --offline --no-project --with pyyaml==6.0.5 python -B quality/enforcement.py coverage

# Inspect revalidation cadence or record a completed subsystem review.
validation-status:
    @uv run --offline --no-project --with pyyaml==6.0.5 python -B quality/enforcement.py cadence

record-validation subsystem:
    @uv run --offline --no-project --with pyyaml==6.0.5 python -B quality/enforcement.py record "$1"

release-gates:
    @uv run --offline --no-project --with pyyaml==6.0.5 python -B quality/enforcement.py release

check-governance:
    @uv run --offline --no-project --with pyyaml==6.0.5 python -B quality/enforcement.py registry

check-mandates:
    @uv run --offline --no-project --with pyyaml==6.0.5 python -B quality/enforcement.py mandates

# Inspect existing Accurate capture logs without running inference.
check-budgets all_log long_log:
    @python3 -B quality/budgets.py "$1" "$2"

# Validate gate logic when it changes, separately from running the checks.
test-enforcement:
    @uv run --offline --no-project --with pyyaml==6.0.5 python -B quality/gate_tests.py

check-consent:
    @python3 -B quality/check_consent.py

check-release-evidence:
    @python3 -B quality/check_release_evidence.py

# Real prepared-runtime offline check (no sockets; uses installed/dev runtime).
test-offline-prepared:
    @PYTHONPATH=runtime:quality python3 -B quality/offline_prepared.py "${LULABYE_TEST_CANDIDATE:-.build/lulabye/usr/lib/lulabye/lulabye}"

# Private Sway/foot real typing, clipboard and verbatim replay check.
test-delivery-desktop:
    #!/usr/bin/env bash
    set -euo pipefail
    candidate="${LULABYE_TEST_CANDIDATE:-$PWD/.build/lulabye/usr/lib/lulabye/lulabye}"
    LULABYE_TEST_CANDIDATE="$candidate" LULABYE_MODE=accurate LULABYE_TEST_VERBATIM=1 python3 native/wayland.py --candidate

test-verbatim: blood-runtime
    @mkdir -p .build
    @TMPDIR="$PWD/.build" PYTHONPATH=runtime:quality python3 -B -m unittest test_verbatim

test-delivery: blood-runtime
    @mkdir -p .build
    @TMPDIR="$PWD/.build" PYTHONPATH=runtime:quality python3 -B -m unittest test_invariants.Delivery

test-workers: blood-runtime
    @mkdir -p .build
    @TMPDIR="$PWD/.build" PYTHONPATH=runtime:quality python3 -B -m unittest test_resources test_invariants.Workers

test-offline:
    @mkdir -p .build
    @TMPDIR="$PWD/.build" PYTHONPATH=runtime:quality python3 -B quality/offline.py

lint-runtime:
    @PYTHONPATH=runtime:quality python3 -B -m unittest test_invariants.RuntimeImports

# Build the model-free GitHub archive from source.
package: workers
    bash packaging/github/build.sh

# Build the public GitHub archive and public Arch package.
release-artifacts: package
    bash packaging/arch/public/build

workers: blood-sdk dust blood-desktop blood-npu
    bash npu/build.sh acoustic
    bash npu/build.sh vad
    bash npu/build.sh partial
    bash runtime/record.sh
    bash runtime/neural.sh
    bash runtime/driver.sh

test: blood-sdk blood-runtime test-blood-wav test-dust
    PYTHONPATH=runtime python3 -m unittest discover -s quality

blood-sdk:
    bash blood/sdk.sh

dust:
    mkdir -p .build
    wayland-scanner client-header layer.xml .build/layer.h
    wayland-scanner private-code layer.xml .build/layer.c
    cc -c .build/layer.c -o .build/layer.o
    cd overlay && ../.build/blood-sdk/blood check && ../.build/blood-sdk/blood lint && ../.build/blood-sdk/blood build overlay --release --emit staticlib --emit-header ../.build/render.h -o ../.build/render.a
    cc -std=c23 -O2 -Wall -Wextra -I.build $(pkg-config --cflags freetype2 harfbuzz) -c overlay/text.c -o .build/text.o
    cc -std=c11 -O2 -Wall -I.build overlay/wayland.c .build/text.o .build/layer.o .build/render.a -lwayland-client -ljson-c $(pkg-config --libs freetype2 harfbuzz) -lm -o lulabye-dust

version:
    @packaging/version.sh --pkgversion

evidence-fixtures:
    uv run --python 3.12 --with pyarrow==27.0.0 python quality/evidence.py prepare

evidence-run:
    python3 quality/evidence.py run --app lulabye --out quality/evidence/results-0.2.0.json

vad-prototype:
    PYTHONPATH=quality .build/quality/env/bin/python -B quality/vad.py --device NPU --app lulabye --out quality/evidence/vad-results.json

vad-refine:
    PYTHONPATH=quality .build/quality/env/bin/python -B quality/vad_refine.py --device NPU --app lulabye --out quality/evidence/vad-refined-results.json

demo:
    ./lulabye-dust --demo

test-dust: dust
    #!/usr/bin/env bash
    set -eu
    cc -O2 -I.build overlay/test.c .build/render.a -lm -o .build/test-render
    .build/test-render
    cc -O2 -Wall -Wextra -I.build overlay/test_text.c .build/text.o .build/render.a $(pkg-config --libs freetype2 harfbuzz) -lm -o .build/test-text
    .build/test-text
    wayland-scanner server-header layer.xml .build/layer-server.h
    cc -Wall -Wextra -I.build test_dust.c .build/layer.o -lwayland-server -o .build/test-dust
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    cat > "$tmp/hyprctl" <<'EOF'
    #!/bin/bash
    if [[ "$2" == activewindow ]]; then
      echo '{"monitor":2,"at":[2660,60],"size":[2300,1440]}'
    elif [[ "$TEST_SCALE" == 1 ]]; then
      echo '[{"id":2,"scale":1,"x":2560,"y":0,"name":"DP-2","width":2560,"height":1440}]'
    else
      echo '[{"id":2,"scale":1.5,"x":2560,"y":0,"name":"DP-2","width":3840,"height":2160}]'
    fi
    EOF
    chmod +x "$tmp/hyprctl"
    for scale in 1 1.5; do
      for style in dust blood; do
        TEST_SCALE="$scale" LULABYE_ANIMATION="$style" PATH="$tmp:$PATH" .build/test-dust
      done
    done
    unset LULABYE_ANIMATION
    export XDG_CONFIG_HOME="$tmp"
    mkdir "$tmp/lulabye"
    test "$(./lulabye-dust --style)" = dust
    echo blood > "$tmp/lulabye/animation"
    test "$(./lulabye-dust --style)" = blood
    test "$(LULABYE_ANIMATION=dust ./lulabye-dust --style)" = dust

blood-unit:
    cd blood && PATH="$PWD/../.build/blood-sdk:$PATH" blood test --release

test-blood-wav: blood-unit
    mkdir -p .build/blood
    cd blood && ../.build/blood-sdk/blood build lulabye --release --emit cdylib -o ../.build/blood/wav.so
    python3 blood/test_wav.py

blood-runtime: blood-sdk
    bash runtime/driver.sh

blood-native:
    bash native/build.sh

blood-build-tools:
    uv pip install --target .build/build-tools patchelf==0.17.2.4

test-blood-operators:
    cd operators && ../.build/blood-sdk/blood test --release && ../.build/blood-sdk/blood check && ../.build/blood-sdk/blood lint

test-blood-functions:
    cd operators && ../.build/blood-sdk/blood build operators --release --emit cdylib -o ../.build/operators.so
    bash operators/tools.sh
    PYTHONPATH=.build/graph-tools .build/graph-tools/python operators/check.py

blood-operator-wave task:
    bash operators/wave.sh "$1"

blood-npu:
    bash npu/build.sh

blood-desktop:
    bash npu/build.sh desktop

test-blood-desktop: blood-desktop
    cd .build/npu-only && ../blood-sdk/blood test --engine vm
    python3 native/test.py --direct
    python3 npu/test_cli.py --desktop
    python3 native/wayland.py --direct

blood-npu-compile: blood-npu blood-desktop
    grep '  ctc/tokens.txt$' packaging/arch/model.sha256 | sha256sum --check
    mkdir -p .build/npu-ir
    cc -O2 -std=c11 -Wall -Wextra -Werror -I.build/ze npu/compile.c -lze_loader -o .build/npu-ir/compile
    python3 npu/compile.py

blood-upgrade-timing:
    bash packaging/arch/time-upgrade

quality-fixtures:
    uv run --python 3.12 --with pyarrow==27.0.0 python quality/fixtures.py

quality-release:
    python3 quality/release.py

quality-candidate name:
    python3 quality/prepare.py "$1"
    python3 quality/candidates.py "$1"
    python3 quality/score.py "$1" ".build/quality/$1/.build/npu-ir/lulabye-desktop"

quality-validation:
    uv run --python 3.12 --with pyarrow==27.0.0 python quality/fixtures.py --validation
    python3 quality/release.py --validation
