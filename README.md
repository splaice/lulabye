# LulaBye

![LulaBye turns speech into text locally on Omarchy using an Intel NPU](docs/images/01-lulabye.png)

LulaBye replaces Superwhisper on Omarchy. Hold **Right Alt**, speak English, and release to type into the focused window. **Alt + Space** toggles recording. Once installed, dictation works offline without an account or API key.

[Download LulaBye for the Intel NPU](https://github.com/splaice/lulabye/releases/tag/v0.2.1) · [Installation](#installation) · [Terminal demo](docs/images/06-terminal.mp4) · [Benchmarks](#benchmarks) · [Changelog](CHANGELOG.md)

## Installation

LulaBye targets **x86-64 Omarchy with Hyprland and an Intel NPU**. Tested on an Intel Core 5 320 with intel-npu-driver 1.39.1. Other driver and hardware combinations are unverified. There is no CPU fallback.

Allow several GB of free space. Setup downloads the [model inputs](packaging/github/models.py), [dictionaries and temporary compiler](packaging/github/install.sh) from upstream. Review their [terms](NOTICE.md) before running setup. The installer checks the downloads, compiles seven graphs for your NPU, and tests both modes with an ALSA sample. It leaves your dictation provider unchanged.

Choose one installation method. Both use the same runtime and upstream inputs.

### Pacman

Pacman installs the commands and dependencies. Run setup once per desktop user without sudo. **Upgrading from 0.2.0?** Finish recording before upgrading, then rerun `lulabye-setup` to prepare the voice activity detector. If you previously installed the tarball, follow the backup steps below first so that its links do not shadow the pacman commands.

```bash
(
  set -eu
  cd "$(mktemp -d)"
  base=https://github.com/splaice/lulabye/releases/download/v0.2.1
  pkg=lulabye-0.2.1-1-x86_64.pkg.tar.zst
  curl -fLO "$base/$pkg"
  curl -fLO "$base/$pkg.sha256"
  sha256sum -c "$pkg.sha256"
  sudo pacman -U "./$pkg"
  lulabye-setup
)
```

After setup, [activate LulaBye](#activation). Pacman installs the runtime in `/usr/lib/lulabye` and the commands in `/usr/bin`. The private compiled NPU models are kept per user in `${XDG_DATA_HOME:-$HOME/.local/share}/lulabye/models`; they survive package reinstalls and removal. Rerun `lulabye-setup` to rebuild them or after a package model/layout change. To uninstall, switch providers, run `sudo pacman -R lulabye` and optionally delete the private models directory. Keep all prepared files private.

### Tarball

Install the dependencies and check for an accessible accelerator.

```bash
sudo pacman -S --needed intel-npu-driver level-zero-loader python uv curl ffmpeg alsa-utils libsndfile pipewire-audio wayland wtype wl-clipboard json-c freetype2 harfbuzz
ls -l /dev/accel/accel0
```

The tarball is a separate **per-user** install: its `install.sh` copies the runtime to `~/.local/share/lulabye-0.2.1` and creates links in `~/.local/bin`. For a system package installation under `/usr`, use the pacman method above.

Run this in Bash as your desktop user. Only the dependency installation above needs sudo.

```bash
(
  set -eu
  cd "$(mktemp -d)"
  base=https://github.com/splaice/lulabye/releases/download/v0.2.1
  name=lulabye-0.2.1-1-x86_64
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
command -v omarchy-dictation-lulabye && omarchy dictation use lulabye
omarchy default dictation
```

If you kept Superwhisper installed, switch back with `omarchy dictation use superwhisper`.

<details>
<summary>NPU access and reinstalling</summary>

If the device is missing, check hardware support and the Intel driver. If the device exists but your account lacks read/write access, the [included udev rule](71-lulabye-npu.rules) grants access to the active local session. Run the following from the extracted archive directory or, for pacman, from `/usr/lib/lulabye`.

```bash
sudo install -Dm644 71-lulabye-npu.rules /etc/udev/rules.d/71-lulabye-npu.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --action=change --settle /sys/class/accel/accel0
```

Then run `lulabye-setup` for pacman or `bash install.sh` for the tarball.

**Tarball only.** Setup refuses to overwrite an existing install. To reinstall after a driver change, switch providers and finish recording first. These commands remove only links pointing to this build and keep the old files as a backup. Then repeat installation.

```bash
app="${XDG_DATA_HOME:-$HOME/.local/share}/lulabye-0.2.1" # use the installed version
for cmd in lulabye omarchy-dictation-lulabye; do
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
lulabye file sample.wav
lulabye file sample.wav --mode accurate
lulabye file sample.wav --raw
```

### Recording animation

[![Click to watch the Blood animation around a terminal during dictation](docs/images/06-terminal.png)](docs/images/06-terminal.mp4)

The [five-second demo](docs/images/06-terminal.mp4) shows the renderer in a terminal with simulated microphone levels. To switch from the default Dust animation to Blood and try it without recording, run

```bash
dir="${XDG_CONFIG_HOME:-$HOME/.config}/lulabye"
mkdir -p "$dir"
echo blood > "$dir/animation"
if [[ -x /usr/lib/lulabye/lulabye-dust ]]; then
  /usr/lib/lulabye/lulabye-dust --demo --text "Leave the light on for me."
elif [[ -x /usr/lib/lulabye/runtime/lulabye-dust ]]; then
  /usr/lib/lulabye/runtime/lulabye-dust --demo --text "Leave the light on for me."
else
  "${XDG_DATA_HOME:-$HOME/.local/share}/lulabye-0.2.1/lulabye-dust" --demo --text "Leave the light on for me."
fi
```

Use `echo dust > "$dir/animation"` to restore Dust.

Live text follows the recording style. Blood uses **Capillary** (Fraunces with a liquid underline); Dust uses **Stardrift** (Manrope with gathering sparks). Both fonts are built in. Long phrases show the newest words, and the line clears when you stop recording. The text can change as you speak; only the final transcript is delivered.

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

[Blood](https://blood-lang.org/) handles audio features, [Level Zero inference](npu/README.md), decoding, voting, punctuation, the runtime driver and animation. A small C bridge talks to Wayland. OpenVINO compiles the models during setup. The installed workers run directly on the NPU.

### Build from source

Version metadata lives in `VERSION` (upstream release, currently `0.2.1`) and
`PKGREL` (Arch package revision). `packaging/version.sh` derives package and
release values for build scripts and PKGBUILD templates; for example
`./packaging/version.sh --pkgversion` prints `0.2.1-1` and
`./packaging/version.sh --tag` prints `v0.2.1`.

For local policy checks, run `just verify`. Before distributing a release,
run `just release-gates` separately. See [verification setup and scope](quality/enforcement.md).

With the dependencies above, install `base-devel`, `git` and `just`. The overlay uses C23 `#embed` (GCC 15+). From the checkout, run

```bash
just test
just package
```

The recipes fetch Blood 0.0.28 and pinned Level Zero headers. The archive and checksum appear in `dist/`. Extract the archive and run its installer as above. [Local development packages](runtime/README.md) contain device-specific data and must stay local.

Build the public pacman package with `bash packaging/arch/public/build` (or `just release-artifacts` to build both public artifacts). It uses the checksum-pinned 0.2.1-1 release archive and writes the package and checksum to `dist/public/`. Test with `bash packaging/arch/public/test-install dist/public/lulabye-0.2.1-1-x86_64.pkg.tar.zst` on a supported NPU. Pass a previous package as a second argument to test an upgrade. See [RELEASING.md](RELEASING.md) for the complete packaging and GitHub release runbook.

## License

LulaBye's original code is available under the [MIT License](LICENSE). See [third-party notices](NOTICE.md) for runtime components, evaluation data and separately downloaded resources.
