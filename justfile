set positional-arguments

default:
    @just --list
# Install the tested archive and migrate this checkout's shortcuts
install:
    #!/usr/bin/env bash
    set -euo pipefail
    archive=$(just package-path)
    if [[ ! -e "$archive" ]]; then just package; fi
    (cd dist && sha256sum -c BLOOD-SHA256SUMS)
    for name in lulabye omarchy-dictation-lulabye; do
      link="$HOME/.local/bin/$name"
      if [[ -e "$link" && ! "$link" -ef ./lulabye && ! "$link" -ef /usr/bin/lulabye ]]; then
        echo "Existing command $link is unrelated to this checkout. Leaving it alone." >&2
        exit 1
      fi
    done
    sudo pacman -U "$archive"
    if [[ ! -r /dev/accel/accel0 || ! -w /dev/accel/accel0 ]]; then
      sudo udevadm control --reload-rules
      sudo udevadm trigger --action=change --settle /sys/class/accel/accel0
    fi
    config="${XDG_CONFIG_HOME:-$HOME/.config}/lulabye"
    mkdir -p "$config"
    if [[ ! -e "$config/vocabulary.toml" && ! -L "$config/vocabulary.toml" ]]; then
      vocabulary=vocabulary.toml
      previous="${XDG_CONFIG_HOME:-$HOME/.config}/murmur/vocabulary.toml"
      if [[ -f "$previous" ]] && pacman -Qq murmur-npu >/dev/null 2>&1; then
        vocabulary="$previous"
      fi
      install -m600 "$vocabulary" "$config/vocabulary.toml"
    fi
    # The packaged commands also have these names. Only move our own symlinks.
    backup=$(mktemp -d "$config/checkout-links.XXXXXX")
    restore() {
      for old in "$backup"/*; do
        if [[ -L "$old" ]]; then mv -n "$old" "$HOME/.local/bin/"; fi
      done
      echo 'Package remains installed. Restored previous checkout links.' >&2
    }
    trap restore ERR
    for name in lulabye omarchy-dictation-lulabye; do
      link="$HOME/.local/bin/$name"
      if [[ -L "$link" && "$link" -ef ./lulabye ]]; then mv "$link" "$backup/"; fi
    done
    hash -r
    /usr/bin/lulabye setup
    pacman -Qk lulabye
    trap - ERR
    echo "Previous links, if present, saved in $backup"

# Path to the local release
package-path:
    @source packaging/arch/PKGBUILD.blood && echo "dist/$pkgname-$pkgver-$pkgrel-x86_64.pkg.tar.zst"

# Rehearse install, real NPU inference, upgrade and removal without sudo
test-package:
    #!/usr/bin/env bash
    set -eu
    archive=$(just package-path)
    if [[ ! -e "$archive" ]]; then just package; fi
    (cd dist && sha256sum -c BLOOD-SHA256SUMS)
    packaging/arch/test-install "$archive"

# Remove generated build intermediates only
clean:
    rm -rf .build

setup: deps build ctc

# Install Intel userspace support on Arch (requires sudo)
npu-deps:
    sudo pacman -S --needed intel-npu-driver level-zero-loader

# Give the active local desktop session Intel NPU access across reboots
npu-access:
    udevadm verify 71-lulabye-npu.rules
    sudo install -m 0644 71-lulabye-npu.rules /etc/udev/rules.d/71-lulabye-npu.rules
    sudo udevadm control --reload-rules
    sudo udevadm trigger --action=change --settle /sys/class/accel/accel0
    ./lulabye doctor

# Transcribe a local ALSA speech sample without using the microphone
smoke device="CTC":
    #!/usr/bin/env bash
    set -eu
    sample=$(mktemp --suffix=.wav)
    trap 'rm -f "$sample"' EXIT
    ffmpeg -loglevel error -y -i /usr/share/sounds/alsa/Front_Center.wav -ac 1 -ar 16000 "$sample"
    ./lulabye file "$sample" --device "$1"

# Intel's native x86-64 bundle includes Runtime, Tokenizers and GenAI
deps:
    #!/usr/bin/env bash
    set -euo pipefail
    [[ ! -f sdk/.ready ]] || exit 0
    mkdir -p sdk
    curl -fLSs --retry 3 https://storage.openvinotoolkit.org/repositories/openvino_genai/packages/2026.5.1/linux/openvino_genai_ubuntu24_2026.5.1.0_x86_64.tar.gz | tar xz -C sdk --strip-components=1
    test -n "$(find -H sdk -name whisper_pipeline.hpp -print -quit)"
    touch sdk/.ready

build: dust
    #!/usr/bin/env bash
    set -eu
    header=$(find -H sdk -name whisper_pipeline.hpp -print -quit)
    lib=$(find -H sdk -name libopenvino_genai.so -print -quit)
    core=$(find -H sdk -name libopenvino.so -print -quit)
    tbb=$(find -H sdk -name 'libtbb.so*' -print -quit)
    [[ -n "$header" && -n "$lib" && -n "$core" ]] || { echo 'Missing SDK. Run just deps.' >&2; exit 1; }
    libs=("${lib%/*}" "${core%/*}")
    if [[ -n "$tbb" ]]; then libs+=("${tbb%/*}"); fi
    # DT_RPATH also resolves indirect SDK dependencies such as the GGUF frontend.
    flags=(-Wl,--disable-new-dtags)
    for dir in "${libs[@]}"; do
      flags+=("-L$dir" "-Wl,-rpath,\$ORIGIN/$dir" "-Wl,-rpath-link,$dir")
    done
    c++ -std=c++20 -O3 -DNDEBUG -pthread -Wall -Wextra -isystem "${header%/openvino/genai/*}" -isystem sdk/runtime/include lulabye.cpp "${flags[@]}" -lopenvino_genai -lopenvino -lfftw3f -lsndfile $(pkg-config --cflags --libs tomlplusplus) -o lulabye
    env -u LD_LIBRARY_PATH ./lulabye --help >/dev/null

model:
    #!/usr/bin/env bash
    set -eu
    mkdir -p model
    for name in config.json generation_config.json preprocessor_config.json tokenizer_config.json tokenizer.json special_tokens_map.json openvino_{encoder_model,decoder_model,tokenizer,detokenizer}.{bin,xml}; do
      [[ ! -s "model/$name" ]] || continue
      curl -fsSL --retry 3 "https://huggingface.co/OpenVINO/whisper-tiny-int8-ov/resolve/main/$name" -o "model/$name.part"
      mv "model/$name.part" "model/$name"
    done

doctor *args:
    ./lulabye doctor "$@"

toggle *args:
    ./lulabye toggle "$@"

file path *args:
    ./lulabye file "$@"

# Exercise the native worker without downloading models or accessing a microphone
test:
    #!/usr/bin/env bash
    set -euo pipefail
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    export XDG_RUNTIME_DIR="$tmp" PATH="$tmp:$PATH"
    c++ -std=c++20 -O2 -pthread -Wall -Wextra -DTEST_ENGINE lulabye.cpp -lsndfile $(pkg-config --cflags --libs tomlplusplus) -o "$tmp/check"
    cp vocabulary.toml lulabye.lua "$tmp"
    export LULABYE_CONFIG="$tmp/vocabulary.toml"
    unset DBUS_SESSION_BUS_ADDRESS
    cd "$tmp"
    ffmpeg -loglevel error -f lavfi -i 'aevalsrc=0.5:s=16000:d=0.5' -f f32le sample.raw
    ffmpeg -loglevel error -f f32le -ar 16000 -ac 1 -i sample.raw 'test file.wav'
    [[ $(check file 'test file.wav' --device CTC) == 'Hello world.' ]]
    if check file missing.wav || check doctor --device AUTO; then exit 1; fi
    printf '%s\n' '#!/bin/bash' 'cat sample.raw' 'echo $$ > pid' 'exec sleep 4' > pw-record
    printf '%s\n' '#!/bin/bash' 'cat > copied' > wl-copy
    chmod +x pw-record wl-copy
    script -qec 'check toggle --device NPU' /dev/null </dev/null > terminal &
    worker=$!
    for i in {1..100}; do [[ ! -s pid ]] || break; sleep .01; done
    test -s pid
    check toggle
    wait "$worker"
    grep -q 'Transcript: Hello world.' terminal
    grep -q 'Copied to clipboard' terminal
    [[ $(cat copied) == 'Hello world.' ]]
    if kill -0 "$(cat pid)" 2>/dev/null; then exit 1; fi
    if FAIL_LOAD=1 check toggle; then exit 1; fi
    phrase='can i run the n p u and c p u with open a i'
    [[ $(TEST_TRANSCRIPT="$phrase" check file 'test file.wav') == 'Can I run the NPU and CPU with OpenAI?' ]]
    [[ $(TEST_TRANSCRIPT="$phrase" check file 'test file.wav' --raw) == "$phrase" ]]
    for greeting in 'yodde pate' 'you dude'; do
      [[ $(TEST_TRANSCRIPT="$greeting can i use the n p u with open a eye" check file 'test file.wav') == 'You dude, can I use the NPU with OpenAI?' ]]
    done
    [[ $(TEST_TRANSCRIPT='hey comma can i use openai' check file 'test file.wav') == 'Hey, can I use OpenAI?' ]]
    [[ $(TEST_TRANSCRIPT='tell me how to open a file' check file 'test file.wav') == 'Tell me how to open a file.' ]]
    echo '"git hub actions" = "GitHub Actions"' >> vocabulary.toml
    [[ $(TEST_TRANSCRIPT='git hub actions comma use the a p i full stop i like g p u tools' check file 'test file.wav') == 'GitHub Actions, use the API. I like GPU tools.' ]]
    [[ $(TEST_TRANSCRIPT='rapid apiary and input' check file 'test file.wav') == 'Rapid apiary and input.' ]]
    printf '%s\n' '#!/bin/bash' 'cat > typed' > wtype
    printf '%s\n' '#!/bin/bash' 'echo "$*" >> notices' 'echo 93' > notify-send
    chmod +x wtype notify-send
    export DBUS_SESSION_BUS_ADDRESS=test
    export WAYLAND_DISPLAY=test
    printf '%s\n' '#!/bin/bash' 'cat > levels' > lulabye-dust
    chmod +x lulabye-dust
    rm -f pid
    check hold --type
    [[ ! -f pid ]]
    lua -e 'o={bind_hold=function(_,_,press,_,release) start=press;stop=release end}; hl={exec_cmd=function(cmd) assert(cmd:match("hold %-%-type")); assert(os.execute("check hold --type &")) end}; dofile("lulabye.lua"); start(); assert(os.execute("for i in $(seq 100); do test -s levels && exit 0; sleep .01; done; exit 1")); stop()'
    for i in {1..150}; do [[ ! -s typed ]] || break; sleep .01; done
    [[ $(cat typed) == 'Hello world.' ]]
    test ! -e notices
    test -s levels
    echo 'Native worker tests passed'

# Regression check on real speech, with a decimal 200 MB worker RSS budget
budget device="CTC":
    #!/usr/bin/env bash
    set -euo pipefail
    export LULABYE_CHECK_BUDGET=1
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    printf "file '/usr/share/sounds/alsa/%s.wav'\n" Front_Left Rear_Center Front_Right Side_Left Front_Center > "$tmp/list"
    ffmpeg -loglevel error -f concat -safe 0 -i "$tmp/list" -ar 16000 -ac 1 "$tmp/sample.wav"
    result=$(./lulabye file "$tmp/sample.wav" --device "$1")
    echo "$result"
    # Accept both spellings in the fixture without rewriting dictated text.
    words=${result,,}
    if [[ ${words//centre/center} != *front*left*rear*center*front*right*side*left*front*center* ]]; then
      echo "Speech check failed. Expected front left, rear center, front right, side left, front center." >&2
      exit 1
    fi
    ffmpeg -loglevel error -stream_loop -1 -i "$tmp/sample.wav" -t 120 "$tmp/long.wav"
    ./lulabye file "$tmp/long.wav" --device "$1" >/dev/null
    echo "$1 passed the speech check and 120-second worker memory test."

# Fetch and verify NVIDIA Conformer CTC Medium (sherpa-onnx export)
ctc-model:
    #!/usr/bin/env bash
    set -euo pipefail
    mkdir -p ctc
    cd ctc
    fetch() {
      local name=$1 hash=$2
      if echo "$hash  $name" | sha256sum --check --status 2>/dev/null; then return; fi
      curl -fLSs --retry 2 "https://huggingface.co/csukuangfj/sherpa-onnx-nemo-ctc-en-conformer-medium/resolve/1ff1f9cf6cc2ec9f7b57c21d8e3d6262be2942ab/$name" -o "$name.part"
      echo "$hash  $name.part" | sha256sum --check
      mv "$name.part" "$name"
    }
    fetch model.onnx 0b3f57c704dfb3e94716898f17649aef29939625494f35c59b86c7278db512ff
    fetch tokens.txt 1adce7866285e6a4aac6208b120d5b8e4302b7cae5f2ae541c343097773fd988

# Compile once, then measure separate dictation processes on the target device
ctc target="NPU": ctc-model
    #!/usr/bin/env bash
    set -euo pipefail
    case "$1" in
      NPU) mode=CTC ;;
      *) echo "Choose NPU" >&2; exit 1 ;;
    esac
    ./lulabye prepare-ctc "$1"
    LULABYE_CHECK_BUDGET=1 just smoke "$mode"
    just budget "$mode"

test-ctc:
    #!/usr/bin/env bash
    set -eu
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    lib="$PWD/sdk/runtime/lib/intel64"
    c++ -std=c++20 -O1 -isystem sdk/runtime/include test_ctc.cpp -L"$lib" -Wl,--disable-new-dtags,-rpath,"$lib:$PWD/sdk/runtime/3rdparty/tbb/lib" -lopenvino -lfftw3f -o "$tmp/test"
    "$tmp/test" "$tmp"

# Enable push-to-talk without replacing the existing dictation shortcuts
desktop:
    #!/usr/bin/env bash
    set -euo pipefail
    [[ "$PWD" == "$HOME/Projects/lulabye" ]] || { echo "Run from ~/Projects/lulabye"; exit 1; }
    for tool in wtype notify-send hyprctl luac jq; do command -v "$tool" >/dev/null; done
    ./lulabye doctor
    luac -p lulabye.lua
    bindings="$HOME/.config/hypr/bindings.lua"
    line='dofile(os.getenv("HOME") .. "/Projects/lulabye/lulabye.lua")'
    if ! grep -Fxq "$line" "$bindings"; then
      binds=$(hyprctl -j binds)
      if jq -e 'any(.[]; .modmask==68 and (.key|ascii_downcase)=="m")' <<<"$binds" >/dev/null; then
        echo 'Super+Ctrl+M already bound. Leaving bindings unchanged.' >&2
        exit 1
      fi
      backup=$(mktemp "$bindings.lulabye.XXXXXX")
      cp -p "$bindings" "$backup"
      printf '\n%s\n' "$line" >> "$bindings"
      echo "Backed up bindings to $backup"
    fi
    if ! hyprctl reload || ! errors=$(hyprctl -j configerrors) || ! jq -e 'length == 0' <<<"$errors" >/dev/null; then
      hyprctl configerrors || true
      if [[ -n "${backup:-}" ]]; then cp -p "$backup" "$bindings"; hyprctl reload; hyprctl configerrors; fi
      exit 1
    fi
    echo "Hold Super+Ctrl+M to dictate, then release to type."

# Disconnect LulaBye without changing other bindings
desktop-remove:
    #!/usr/bin/env bash
    set -eu
    bindings="$HOME/.config/hypr/bindings.lua"
    cp -p "$bindings" "$bindings.lulabye.$(date +%s).bak"
    sed -i '\|^dofile(os.getenv("HOME") .. "/Projects/lulabye/lulabye.lua")$|d' "$bindings"
    hyprctl reload
    hyprctl configerrors

# Select LulaBye for Omarchy's existing Right Alt and Alt+Space shortcuts
omarchy:
    #!/usr/bin/env bash
    set -euo pipefail
    for tool in omarchy wtype pw-record notify-send hyprctl; do command -v "$tool" >/dev/null; done
    ./lulabye doctor
    previous=$(omarchy default dictation)
    bin="$HOME/.local/bin"
    mkdir -p "$bin"
    for name in lulabye omarchy-dictation-lulabye; do
      link="$bin/$name"
      if [[ ! -e "$link" && ! -L "$link" ]]; then
        ln -s "$PWD/lulabye" "$link"
      fi
      [[ "$link" -ef ./lulabye && "$(command -v "$name")" -ef ./lulabye ]] || {
        echo "Check PATH or an existing command named $name. Dictation unchanged." >&2
        exit 1
      }
    done
    # The previous adapter's stop response can contain the last transcript.
    omarchy dictation use lulabye >/dev/null
    validate() {
      local errors binds
      [[ $(omarchy default dictation) == lulabye ]] || { echo "Backend selection failed." >&2; return 1; }
      hyprctl reload >/dev/null || { echo "Hyprland reload failed." >&2; return 1; }
      # Like omarchy-menu-keybindings, use plain output for Lua bindings.
      for attempt in {1..15}; do
        sleep .1
        errors=$(hyprctl configerrors) || continue
        [[ -z "${errors//[[:space:]]/}" || "$errors" == '[]' ]] || continue
        binds=$(hyprctl binds) || continue
        if grep -Eiq '^[[:space:]]*(description:.*(toggle dictation|dictation.*toggle|start dictation)|arg:.*omarchy-dictation (toggle|start))' <<<"$binds"; then
          return 0
        fi
      done
      if [[ -n "${errors//[[:space:]]/}" && "$errors" != '[]' ]]; then
        printf 'Hyprland config errors\n%s\n' "$errors" >&2
      elif [[ -z "${binds:-}" ]]; then
        echo "Could not read Hyprland bindings." >&2
      else
        echo 'No Omarchy dictation binding found. Check that Hyprland has ~/.local/bin on its PATH.' >&2
      fi
      return 1
    }
    if ! validate; then
      echo "Restoring $previous." >&2
      omarchy dictation use "$previous" >/dev/null
      hyprctl reload
      hyprctl configerrors
      exit 1
    fi
    echo 'LulaBye enabled. Hold Right Alt or toggle with Alt+Space.'

# Switch the standard dictation keys back without reinstalling Superwhisper
superwhisper:
    omarchy dictation use superwhisper
    hyprctl reload
    hyprctl configerrors

# Test real Omarchy routing with isolated defaults and fake desktop tools
test-omarchy:
    #!/usr/bin/env bash
    set -euo pipefail
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_RUNTIME_DIR="$tmp" XDG_CACHE_HOME="$tmp/.cache" PATH="$tmp/.local/bin:$tmp:$PATH"
    unset DBUS_SESSION_BUS_ADDRESS
    mkdir -p "$tmp/.config/omarchy/defaults"
    echo superwhisper > "$tmp/.config/omarchy/defaults/dictation"
    cp justfile vocabulary.toml "$tmp"
    c++ -std=c++20 -O2 -pthread -Wall -Wextra -DTEST_ENGINE lulabye.cpp -lsndfile $(pkg-config --cflags --libs tomlplusplus) -o "$tmp/lulabye"
    cd "$tmp"
    printf '%s\n' '#!/bin/bash' 'case "$*" in configerrors) echo "${ERRORS:-}" ;; binds) echo "${BINDS:-}" ;; reload) echo ok ;; *) exit 1 ;; esac' >hyprctl
    printf '%s\n' '#!/bin/bash' 'echo private-transcript' >omarchy-dictation-superwhisper
    printf '%s\n' '#!/bin/bash' 'cat sample.raw' 'echo $$ > pid' 'exec sleep 5' >pw-record
    printf '%s\n' '#!/bin/bash' 'cat > typed' >wtype
    chmod +x pw-record wtype hyprctl omarchy-dictation-superwhisper
    ffmpeg -loglevel error -f lavfi -i 'aevalsrc=0.5:s=16000:d=0.5' -f f32le sample.raw
    if just omarchy; then exit 1; fi
    [[ $(omarchy default dictation) == superwhisper ]]
    export BINDS=$'bind\n\tdescription: Toggle dictation\n\tdispatcher: __lua'
    if ERRORS='Invalid binding' just omarchy; then exit 1; fi
    [[ $(omarchy default dictation) == superwhisper ]]
    just omarchy > install.log
    if grep -q private-transcript install.log; then exit 1; fi
    [[ $(omarchy default dictation) == lulabye ]]
    omarchy dictation stop
    [[ ! -e pid ]]
    for mode in start toggle; do
      rm -f typed pid
      omarchy dictation "$mode"
      for i in {1..100}; do [[ ! -s pid ]] || break; sleep .01; done
      test -s pid
      if [[ $mode == start ]]; then omarchy dictation start; omarchy dictation stop; else omarchy dictation toggle; fi
      for i in {1..150}; do [[ ! -s typed ]] || break; sleep .01; done
      printf 'Hello world.' | cmp - typed
      echo "$mode passed"
    done
    just superwhisper
    test "$(omarchy default dictation)" = superwhisper

# Native Wayland edge overlay, running only during dictation
dust:
    mkdir -p .build
    wayland-scanner client-header layer.xml .build/layer.h
    wayland-scanner private-code layer.xml .build/layer.c
    cc -c .build/layer.c -o .build/layer.o
    cd overlay && ../.build/blood-sdk/blood check && ../.build/blood-sdk/blood lint && ../.build/blood-sdk/blood build overlay --release --emit staticlib --emit-header ../.build/render.h -o ../.build/render.a
    cc -std=c11 -O2 -Wall -I.build overlay/wayland.c .build/layer.o .build/render.a -lwayland-client -ljson-c -lm -o lulabye-dust

# See the animation around the focused window without capturing audio
preview:
    ./lulabye-dust --preview

# Exercise input transparency, dual-monitor geometry and buffer release
test-dust: dust
    #!/usr/bin/env bash
    set -eu
    c++ -std=c++20 -O2 -I.build test_particles.cpp .build/layer.o -lwayland-client -o .build/test-particles
    .build/test-particles
    cc -O2 -I.build overlay/test.c .build/render.a -lm -o .build/test-render
    .build/test-render
    wayland-scanner server-header layer.xml .build/layer-server.h
    cc -Wall -Wextra -I.build test_dust.c .build/layer.o -lwayland-server -o .build/test-dust
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    printf '%b\n' '#!/bin/bash' 'if [[ "$2" == activewindow ]]; then echo \x27{"monitor":2,"at":[2660,60],"size":[2300,1440]}\x27; else echo \x27[{"id":2,"scale":1.5,"x":2560,"y":0,"name":"DP-2","width":3840,"height":2160}]\x27; fi' > "$tmp/hyprctl"
    chmod +x "$tmp/hyprctl"
    LULABYE_ANIMATION=dust PATH="$tmp:$PATH" .build/test-dust
    LULABYE_ANIMATION=blood PATH="$tmp:$PATH" .build/test-dust
    unset LULABYE_ANIMATION
    export XDG_CONFIG_HOME="$tmp"
    mkdir "$tmp/lulabye"
    test "$(./lulabye-dust --style)" = dust
    echo blood > "$tmp/lulabye/animation"
    test "$(./lulabye-dust --style)" = blood
    test "$(LULABYE_ANIMATION=dust ./lulabye-dust --style)" = dust

# Build the local, hardware-specific NPU release.
package: package-blood

# Compare offscreen renderers pixel-for-pixel and time CTC preprocessing
benchmark device="":
    #!/usr/bin/env bash
    set -euo pipefail
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    lib="$PWD/sdk/runtime/lib/intel64"
    c++ -std=c++20 -O2 -DLULABYE_SCALAR benchmark.cpp -o "$tmp/scalar"
    c++ -std=c++20 -O2 -isystem sdk/runtime/include benchmark.cpp -L"$lib" -Wl,--disable-new-dtags,-rpath,"$lib:$PWD/sdk/runtime/3rdparty/tbb/lib" -lopenvino -lfftw3f -o "$tmp/native"
    for mode in scalar native; do
      echo "$mode"
      "$tmp/$mode" | sha256sum >"$tmp/$mode.sha"
    done
    cmp "$tmp/scalar.sha" "$tmp/native.sha"
    echo 'Identical pixels across 480 frames.'
    if [[ -n "$1" ]]; then just smoke "$1"; fi

# Build the experimental file transcriber alongside ./lulabye
blood:
    bash blood/build.sh

# Exercise the experimental decoder without desktop delivery
blood-file path *args:
    ./lulabye-blood file "$@"

# Run a guarded DS4 experiment in a disposable source snapshot
blood-wave part:
    bash blood/wave.sh "$1"

# Compare Blood kernels against C++ with synthetic data (no model)
test-blood:
    bash blood/build.sh test
    python3 blood/rejections.py

# Compare actual CTC transcripts using prepared local blobs
blood-parity device="CTC": test-blood
    bash blood/parity.sh "$1"

# Fetch the checksum-pinned Linux x86-64 compiler into .build
blood-sdk:
    bash blood/sdk.sh

# Blood kernel contracts without the OpenVINO SDK
blood-unit:
    cd blood && PATH="$PWD/../.build/blood-sdk:$PATH" blood test --release

# Compare NPU wall time on matched short and two-minute public samples
blood-timing:
    bash blood/parity.sh CTC timing

# Interleave identical C++, scalar Blood and SIMD Blood preprocessing workloads
blood-bench:
    bash blood/build.sh bench

# Benchmark a reviewed DS4 snapshot without overwriting the installed worker
blood-trial path:
    bash blood/build.sh trial "$1"

# Build the experimental SIMD real FFT worker without FFTW
blood-fft:
    bash blood/build.sh fft

# Compare complex bins, power, features and speech preprocessing with FFTW
test-blood-fft:
    bash blood/build.sh fft-test

# Require exact transcription parity against the C++ reference
blood-fft-parity device="CTC": blood-fft test-blood-fft
    bash blood/parity.sh "$1" fft

# Compare the two Blood workers with the same NPU and filters
blood-fft-timing:
    bash blood/parity.sh CTC fft-timing

# Show compiler-proved operations and retained runtime checks
blood-prove:
    cd blood && PATH="$PWD/../.build/blood-sdk:$PATH" blood profile lulabye --prove

test-blood-wav: blood-unit
    mkdir -p .build/blood
    cd blood && ../.build/blood-sdk/blood build lulabye --release --emit cdylib -o ../.build/blood/wav.so
    python3 blood/test_wav.py

# Standalone Blood CTC worker with the OpenVINO C ABI
blood-native:
    bash native/build.sh

blood-native-parity device="CTC": blood-native
    bash blood/parity.sh "$1" native

test-blood-native: blood-native
    cd .build/native && ../blood-sdk/blood test --engine vm
    python3 native/test.py

# Inspect imported graph or measure a prepared NPU request in isolation
blood-runtime mode="graph":
    mkdir -p .build
    c++ -std=c++20 -O3 -isystem sdk/runtime/include native/runtime.cpp -Lsdk/runtime/lib/intel64 -Wl,--disable-new-dtags,-rpath,"$PWD/sdk/runtime/lib/intel64:$PWD/sdk/runtime/3rdparty/tbb/lib" -lopenvino -o .build/runtime
    .build/runtime "$1"

blood-native-timing:
    bash blood/parity.sh CTC native-timing

blood-native-corpus device="CTC":
    python3 native/corpus.py "$1"

# Optional public speaker and synthetic accent fixtures for acceptance
blood-fixtures:
    mkdir -p .build
    curl -fsSL https://codeload.github.com/Jakobovski/free-spoken-digit-dataset/zip/26eb9aaf76e81b692f806f9140c2d2777410d7a1 -o .build/digits.zip
    uv pip install --target .build/speech-tools espeakng-loader==0.2.4

blood-accept device="CTC":
    python3 native/acceptance.py "$1"

test-blood-wayland:
    python3 native/wayland.py

blood-build-tools:
    uv pip install --target .build/build-tools patchelf==0.17.2.4

blood-compat device="CTC":
    python3 native/compat.py "$1"

blood-prepare target="NPU": ctc-model blood-native
    ./lulabye-native prepare-ctc "$1"

test-blood-prepare target="NPU":
    python3 native/prepare_test.py "$1"

# Build the local Blood upgrade without changing the C++ archive
package-blood: ctc-model blood-npu-ir blood-npu-compile dust
    bash packaging/arch/build-blood

test-package-blood:
    cd dist && sha256sum -c BLOOD-SHA256SUMS BLOOD-9-SHA256SUMS
    bash packaging/arch/test-install dist/lulabye-0.1.0-10-x86_64.pkg.tar.zst dist/lulabye-0.1.0-9-x86_64.pkg.tar.zst

# Compare the installed Blood worker and the unpacked rollback package
blood-installed-timing:
    bash blood/parity.sh CTC installed-timing

# Standalone operator research, never linked into the desktop worker
test-blood-operators:
    cd operators && ../.build/blood-sdk/blood test --release && ../.build/blood-sdk/blood check && ../.build/blood-sdk/blood lint
    cd operators && ../.build/blood-sdk/blood build operators --release --emit staticlib --emit-header ../.build/operators.h -o ../.build/ops.a
    c++ -std=c++20 -O3 -I.build -isystem sdk/runtime/include operators/compare.cpp .build/ops.a -Lsdk/runtime/lib/intel64 -Wl,--disable-new-dtags,-rpath,"$PWD/sdk/runtime/lib/intel64:$PWD/sdk/runtime/3rdparty/tbb/lib" -lopenvino -o .build/ops
    .build/ops

blood-short: blood-native
    bash native/short.sh

test-blood-functions:
    cd operators && ../.build/blood-sdk/blood build operators --release --emit cdylib -o ../.build/operators.so
    bash operators/tools.sh
    PYTHONPATH=.build/graph-tools .build/graph-tools/python operators/check.py

blood-operator-wave task:
    bash operators/wave.sh "$1"

# Experimental direct Level Zero file worker. Requires a trusted prepared NPU cache.
blood-npu:
    bash npu/build.sh

blood-npu-oracle: blood-npu
    c++ -std=c++20 -O2 -isystem sdk/runtime/include npu/scores.cpp -Lsdk/runtime/lib/intel64 -Wl,--disable-new-dtags,-rpath,"$PWD/sdk/runtime/lib/intel64:$PWD/sdk/runtime/3rdparty/tbb/lib" -lopenvino -o .build/npu-scores

test-blood-npu: blood-npu-oracle
    bash npu/test_scores.sh
    python3 npu/test_cli.py
    python3 native/corpus.py CTC --direct-npu
    python3 native/compat.py CTC --direct-npu
    python3 native/acceptance.py CTC --direct-npu

blood-npu-timing:
    bash native/short.sh ./lulabye-native ./lulabye-npu
    bash native/short.sh ./lulabye ./lulabye-npu

# One-time frontend conversion. Run separately from the device compiler.
blood-npu-ir:
    sha256sum --check packaging/arch/model.sha256
    mkdir -p .build/npu-ir
    c++ -std=c++20 -O2 -isystem sdk/runtime/include npu/export_ir.cpp -Lsdk/runtime/lib/intel64 -Wl,--disable-new-dtags,-rpath,"$PWD/sdk/runtime/lib/intel64:$PWD/sdk/runtime/3rdparty/tbb/lib" -lopenvino -o .build/npu-ir/export
    .build/npu-ir/export

blood-npu-compile: blood-npu blood-desktop
    grep '  ctc/tokens.txt$' packaging/arch/model.sha256 | sha256sum --check
    mkdir -p .build/npu-ir
    cc -O2 -std=c11 -Wall -Wextra -Werror -I.build/ze npu/compile.c -lze_loader -o .build/npu-ir/compile
    python3 npu/compile.py

test-blood-npu-ir: blood-npu-ir blood-npu-compile blood-npu-oracle
    python3 npu/test_compile.py
    bash npu/test_scores.sh .build/npu-ir/ctc/NPU.blob
    python3 npu/test_cli.py --ir
    python3 native/corpus.py CTC --ir-npu
    python3 native/compat.py CTC --ir-npu
    python3 native/acceptance.py CTC --ir-npu

blood-desktop:
    bash npu/build.sh desktop

test-blood-desktop: blood-desktop
    cd .build/npu-only && ../blood-sdk/blood test --engine vm
    python3 native/test.py --direct
    python3 npu/test_cli.py --desktop
    python3 native/wayland.py --direct
    python3 native/corpus.py CTC --desktop
    python3 native/compat.py CTC --desktop
    python3 native/acceptance.py CTC --desktop

blood-release-timing:
    python3 native/wayland.py --timing

check-blood-desktop:
    bash packaging/arch/check-desktop

blood-upgrade-timing:
    bash packaging/arch/time-upgrade

# Download pinned LibriSpeech test splits and prepare local WAVs.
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
