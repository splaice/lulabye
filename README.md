# LulaBye

![LulaBye turns speech into text locally on Omarchy using an Intel NPU](docs/images/01-lulabye.png)

LulaBye replaces Superwhisper on Omarchy. Hold **Right Alt**, speak English, and release to type into the focused window. **Alt + Space** toggles recording. Once installed, dictation works offline without an account or API key.

[Download the Intel NPU preview](https://github.com/splaice/lulabye/releases/tag/v0.1.0-preview.66) · [Installation](#installation) · [Terminal demo](docs/images/06-terminal.mp4) · [Benchmarks](#benchmarks)

## Installation

The preview targets **x86-64 Omarchy with Hyprland and an Intel NPU**. Tested on an Intel Core 5 320 with intel-npu-driver 1.39.1. Other driver and hardware combinations are unverified. There is no CPU fallback.

Allow several GB of free space. Setup downloads the [model inputs](packaging/github/models.py), [dictionaries and temporary compiler](packaging/github/install.sh) from upstream. Review their [terms](NOTICE.md) before running setup. The installer checks the downloads, compiles six graphs on your NPU, and tests both modes with an ALSA sample. It leaves your dictation provider unchanged.

Choose one installation method. Both use the same runtime and upstream inputs.

### Pacman

Pacman installs the commands and dependencies. Run setup once per desktop user without sudo. Finish any recording before upgrading. If you previously installed the tarball, follow the backup steps below first so that its links do not shadow the pacman commands.

```bash
(
  set -eu
  cd "$(mktemp -d)"
  base=https://github.com/splaice/lulabye/releases/download/v0.1.0-preview.66
  pkg=lulabye-preview-0.1.0-66-x86_64.pkg.tar.zst
  curl -fLO "$base/$pkg"
  curl -fLO "$base/$pkg.sha256"
  sha256sum -c "$pkg.sha256"
  sudo pacman -U "./$pkg"
  lulabye-preview-setup
)
```

After setup, [activate LulaBye](#activation). Pacman leaves the private runtime in `${XDG_DATA_HOME:-$HOME/.local/share}/lulabye-preview/pacman-66` across reinstalls and removal. To rebuild after a driver change, finish recording, switch providers, move that directory aside and rerun `lulabye-preview-setup`. To uninstall, switch providers, run `sudo pacman -R lulabye-preview` and optionally delete that directory. Keep all prepared files private.

### Tarball

Install the dependencies and check for an accessible accelerator.

```bash
sudo pacman -S --needed intel-npu-driver level-zero-loader python uv curl ffmpeg alsa-utils libsndfile pipewire-audio wayland wtype wl-clipboard json-c
ls -l /dev/accel/accel0
```

Run this in Bash as your desktop user. Only the dependency installation above needs sudo.

```bash
(
  set -eu
  cd "$(mktemp -d)"
  base=https://github.com/splaice/lulabye/releases/download/v0.1.0-preview.66
  name=lulabye-0.1.0-preview.66-x86_64
  curl -fLO "$base/$name.tar.gz"
  curl -fLO "$base/$name.tar.gz.sha256"
  sha256sum -c "$name.tar.gz.sha256"
  tar -xzf "$name.tar.gz"
  bash "$name/install.sh"
)
```

### Activation

For the tarball, make sure `~/.local/bin` is on your desktop session's PATH. To switch the default shortcuts to LulaBye, run

```bash
command -v omarchy-dictation-lulabye-preview && omarchy dictation use lulabye-preview
omarchy default dictation
```

If you kept Superwhisper installed, switch back with `omarchy dictation use superwhisper`.

<details>
<summary>NPU access and reinstalling</summary>

If the device is missing, check hardware support and the Intel driver. If the device exists but your account lacks read/write access, the [included udev rule](71-lulabye-npu.rules) grants access to the active local session. Run the following from the extracted archive directory or, for pacman, from `/usr/lib/lulabye-preview`.

```bash
sudo install -Dm644 71-lulabye-npu.rules /etc/udev/rules.d/71-lulabye-npu.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --action=change --settle /sys/class/accel/accel0
```

Then run `lulabye-preview-setup` for pacman or `bash install.sh` for the tarball.

**Tarball only.** Setup refuses to overwrite an existing install. To reinstall after a driver change, switch providers and finish recording first. These commands remove only links pointing to this build and keep the old files as a backup. Then repeat installation.

```bash
app="${XDG_DATA_HOME:-$HOME/.local/share}/lulabye-preview-66"
for cmd in lulabye-preview omarchy-dictation-lulabye-preview; do
  link="$HOME/.local/bin/$cmd"
  if [[ $(readlink "$link") == "$app/$cmd" ]]; then unlink "$link"; fi
done
mv -T --no-clobber "$app" "$app.backup-$(date +%s)"
```

</details>

## Dictation

**Accurate** is the shortcut default. It combines FastConformer, Parakeet and Conformer Medium, using ELECTRA to help choose words. **Fast** is the file default and uses FastConformer alone. Both keep spoken corrections and hesitations. Formatting adjusts punctuation and sentence case. Use `--raw` to skip it.

For a mono 16 kHz recording between 0.25 and 120 seconds, try

```bash
lulabye-preview file sample.wav
lulabye-preview file sample.wav --mode accurate
lulabye-preview file sample.wav --raw
```

### Recording animation

[![Click to watch the Blood animation around a terminal during dictation](docs/images/06-terminal.png)](docs/images/06-terminal.mp4)

The [five-second demo](docs/images/06-terminal.mp4) shows the renderer in a terminal with simulated microphone levels. To switch from the default Dust animation to Blood and preview it without recording, run

```bash
dir="${XDG_CONFIG_HOME:-$HOME/.config}/lulabye"
mkdir -p "$dir"
echo blood > "$dir/animation"
"${XDG_DATA_HOME:-$HOME/.local/share}/lulabye-preview-66/lulabye-dust" --preview
```

Use `echo dust > "$dir/animation"` to restore Dust.

## Benchmarks

![Fast processed two minutes of audio in 576 ms versus 1,022 ms for the retired C++ baseline](docs/images/02-speed.png)

Median of nine runs on the same Intel NPU with two minutes of repeated speech. Accurate took 1,259 ms. The old baseline was faster on short clips. These times measure file transcription, excluding recording.

![Accurate made 45% fewer word errors than the original C++ version](docs/images/03-accuracy.png)

![Accurate had 27 word errors and Superwhisper Cloud had 22](docs/images/04-cloud.png)

| Engine | Word errors out of 574 | Word error rate |
| --- | ---: | ---: |
| Original C++ baseline | 49 | 8.54% |
| LulaBye Accurate | 27 | 4.70% |
| Superwhisper Cloud | 22 | 3.83% |

The [35-clip comparison](quality/README.md) uses 20 LibriSpeech readings and 15 MINDS-14 requests. Some clips informed development. The models and code both changed, so these results measure the complete systems. Word error rate ignores punctuation and case. The Cloud results come from saved comparisons.

## How it works

![What Blood replaced in LulaBye’s speech and rendering pipeline](docs/images/05-runtime.png)

[Blood](https://blood-lang.org/) handles audio features, [Level Zero inference](npu/README.md), decoding and animation. Python coordinates workers, voting and punctuation. A small C bridge talks to Wayland. OpenVINO compiles the models during setup. The installed workers run directly on the NPU.

### Build from source

For local policy checks, run `just verify`. Before distributing a release,
run `just release-gates` separately. See [verification setup and scope](quality/enforcement.md).

With the dependencies above, install `base-devel`, `git` and `just`. From the checkout, run

```bash
just test
just package
```

The recipes fetch Blood 0.0.19 and pinned Level Zero headers. The archive and checksum appear in `dist/`. Extract the archive and run its installer as above. [Local development packages](preview/README.md) contain device-specific data and must stay local.

Build the public pacman package with `bash packaging/arch/public/build`. It uses the checksum-pinned preview.66 release archive and writes the package and checksum to `dist/public/`. Test with `bash packaging/arch/public/test-install dist/public/*.pkg.tar.zst` on a supported NPU. Pass a previous package as a second argument to test an upgrade.

## License

LulaBye's original code is available under the [MIT License](LICENSE). See [third-party notices](NOTICE.md) for runtime components, evaluation data and separately downloaded resources.
