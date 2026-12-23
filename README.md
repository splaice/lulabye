# LulaBye

English dictation for Omarchy, PipeWire and Wayland. All speech model inference runs on an Intel NPU. The CPU handles audio preparation, CTC decoding, text cleanup and desktop integration. A missing device or incompatible graph stops transcription. There is no idle worker.

## Blood release · 0.1.0-10

The local x86-64 Arch package installs the Blood desktop worker as `/usr/bin/lulabye`. It calls [Level Zero](npu/README.md) directly and reads the native graph from `/usr/share/lulabye/ctc/NPU.blob`. Blood paints the optional overlay through a C Wayland host. The release includes neither OpenVINO nor a model compiler. The graph is specific to the build machine’s NPU and driver. Rebuild and reinstall after an incompatible change. Only use locally trusted graphs.

### Build and install

Install the Intel NPU driver and development prerequisites below. Use `just blood-sdk` for Blood 0.0.19 and `just deps` for the OpenVINO 2026.5.1 SDK. Run `just package` to verify the model, produce fixed-shape IR, compile it for the device and create the unsigned archive. Run `just test-package` for a private installation test. With the previous release and its checksums in dist, `just test-package-blood` also exercises upgrade and rollback.

To install from the project root, run

```sh
(cd dist && sha256sum -c BLOOD-SHA256SUMS && sudo pacman -U ./lulabye-0.1.0-10-x86_64.pkg.tar.zst)
```

Run `lulabye setup` as the desktop user on a new installation. An upgrade preserves personal settings and ignores old model caches. Check with `lulabye doctor` or run `just check-blood-desktop` for a two-minute comparison on public audio. To restore the previous Blood worker, run

```sh
(cd dist && sha256sum -c BLOOD-9-SHA256SUMS && sudo pacman -U ./lulabye-0.1.0-9-x86_64.pkg.tar.zst)
```

To restore the original C++ release, run

```sh
(cd dist && sha256sum -c ROLLBACK-SHA256SUMS && sudo pacman -U ./lulabye-0.1.0-1-x86_64.pkg.tar.zst)
```

## Development workers

The [checkout](blood/README.md) uses a separate graph. Run `just blood-build-tools` to install patchelf for the development OpenVINO helper. The following commands prepare the checkout graph and test the direct desktop worker.

```sh
just blood-prepare NPU
just blood-desktop
./lulabye-desktop doctor
./lulabye-desktop file sample.wav
```

The installed `lulabye prepare-ctc NPU` validates the packaged graph. For file-only tests use `just blood-npu` and `./lulabye-npu file sample.wav --raw`. See [SPEC.md](SPEC.md) for acceptance tests. Run `just blood-upgrade-timing` with both archives and the prepared checkout graph to measure release-to-text latency in private Sway.

## Development checkout and shortcuts

For an unpackaged developer install, run `just omarchy` from the built project in a desktop terminal. This links LulaBye and its adapter into `~/.local/bin`, selects LulaBye with Omarchy, and reloads and checks Hyprland. Keep the project in place. Use `just superwhisper` to switch back.

Hold **Right Alt** while speaking, then release it. Alternatively press **Alt+Space** to start and again to stop. Keep the terminal focused while LulaBye types. Review the text and press Enter yourself. No clipboard or background service is needed.

## Optional separate shortcut

From `~/Projects/lulabye`, run `just desktop` once after building and preparing the NPU model. The installer checks the model and shortcut, backs up your Hyprland bindings, adds a reference to `lulabye.lua`, reloads Hyprland and checks for configuration errors. Keep this project at that path. Run `just desktop-remove` to disconnect it.

Hold **Super+Ctrl+M** to record. Release M to finish. LulaBye shows the selected animation during recording and types into the focused window with wtype. Keep the intended editor focused until text arrives. The recording limit is 120 seconds. This optional binding works independently of Omarchy’s selected backend.

To use the clipboard instead, start with `just toggle &`, speak, then run `just toggle`. An interactive terminal shows the transcript. Clipboard managers may retain it. Add `--type` to the first command for direct typing.

## Voice-reactive animation

Dust is the default. Select blood for your account by running the following commands. The next recording reads the setting. Change `blood` to `dust` to switch back.

```sh
dir="${XDG_CONFIG_HOME:-$HOME/.config}/lulabye"
mkdir -p "$dir"
echo blood > "$dir/animation"
/usr/lib/lulabye/lulabye-dust --style
/usr/lib/lulabye/lulabye-dust --preview
```

The preview lasts five seconds and uses synthetic levels. From a checkout, try `LULABYE_ANIMATION=blood just preview` or `LULABYE_ANIMATION=dust just preview` to override the setting for one run. Splatters build from sparse marks at mid-height to denser clusters at both bottom corners. Additional spray spans the full width of the lowest 10% of the window. Speech intensifies the spray. Small specks cling to the window and larger stains run downward. Each mark fades over 4.5 seconds. Beads detach and splash into a shallow pool along the bottom. Dust uses the Omarchy theme.

The renderer snapshots the focused window position when recording starts. Keep that window in place until delivery. Four transparent Wayland layers cover the edge strips only. They request no pointer or keyboard input. The helper receives amplitude bytes over a pipe, has no access to the recording file descriptor and exits after the fade. Set `LULABYE_NO_DUST=1` for an invocation to disable the indicator.

Use `just test-dust` to check placement, brightness, fade and buffer memory. Its compositor test uses a private Wayland peer and requires Wayland server development headers. The separate renderer's memory is additional to the worker RSS shown by `just budget`.

Run `just benchmark` with the SDK installed to time CTC preprocessing and compare the historical C++ scalar and native rendering at 1× and 2×. It checks all 480 offscreen frames for identical pixels. After building and preparing the model, `just benchmark CTC` also reports NPU sample latency and peak worker RSS. Renderer timings exclude hashing and compositor work.

## Vocabulary and punctuation

Edit `vocabulary.toml` in this directory. LulaBye reads it for each dictation. For a personal copy, put the complete file at `~/.config/lulabye/vocabulary.toml` (or set `LULABYE_CONFIG` to its path). Whole phrases match without regard to ASCII case. Longer phrases take priority. Replacement text keeps its spelling.

```toml
capitalize = true
punctuate = true

[replacements]
"n p u" = "NPU"
"git hub actions" = "GitHub Actions"
```

LulaBye capitalizes sentence starts and the pronoun I. It adds a final period or a question mark based on the opening word. Say “comma”, “full stop”, “question mark”, “exclamation mark” or “exclamation point” to insert punctuation. These rules can misread literal phrases or questions. Use `just toggle --raw &` or `just file sample.wav --raw` to bypass cleanup.

## Development prerequisites and C++ reference

Use the project directly from `~/Projects/lulabye`. Building requires the Blood SDK, json-c, Level Zero, Wayland client headers and wayland-scanner, just, a C++20 compiler, pkg-config, tomlplusplus, libsndfile headers, FFTW, nlohmann-json, curl and tar. Tests also use FFmpeg, the ALSA speech samples, Lua and util-linux. Desktop integration requires Omarchy's Lua bindings, jq, pw-record, notify-send, wtype and wl-copy.

1. On Arch use `just npu-deps` for Intel userspace drivers. If access to /dev/accel/accel0 is denied, `just npu-access` installs a udev rule granting the active desktop session access. To undo, remove /etc/udev/rules.d/71-lulabye-npu.rules with sudo and reboot.
2. Run `just setup` to download the [native Intel SDK](https://docs.openvino.ai/2026/get-started/install-openvino/install-openvino-genai.html), build LulaBye, and run `just ctc`. For an existing installation `just build` rebuilds the executable without re-downloading or compiling models.
3. Run `just doctor` to check loading, `just smoke` to transcribe the short ALSA sample, and `just omarchy` to enable the standard shortcuts.

The default model is the [sherpa-onnx export](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-ctc-en-conformer-medium) of [NVIDIA English Conformer CTC Medium](https://catalog.ngc.nvidia.com/orgs/nvidia/teams/nemo/models/stt_en_conformer_ctc_medium). See [model attribution](packaging/arch/NOTICE). LulaBye verifies both files, reshapes the graph for eight-second windows and compiles it locally. Re-run `just ctc` to refresh checkout weights after model or driver changes. Compilation can exceed 200 MB. The compiled model is reused for dictation. See the [model comparison](quality/README.md) for accuracy, latency and memory measurements.

## Checks and comparisons

- `just budget` checks word order and runs a two-minute memory test. It fails above 200,000,000 bytes peak worker RSS. This excludes recorder, clipboard and external driver allocations. Ordinary dictation warns on overages.
- `just test` simulates capture, transcription, notifications, typing, shortcut release and clipboard delivery. `just test-ctc` uses a synthetic NPU graph.
- `just file sample.wav` takes mono 16 kHz audio up to 120 seconds.
- The C++ reference can also use [Whisper Tiny INT8](https://huggingface.co/OpenVINO/whisper-tiny-int8-ov) with `just model` and `--device NPU`. The Blood package uses Conformer CTC exclusively.
