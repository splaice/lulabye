# LulaBye changelog

## 0.2.1 — 2027-01-01

[GitHub release](https://github.com/splaice/lulabye/releases/tag/v0.2.1) · Arch package `0.2.1-1`

- Live text now appears as you dictate. Dust gathers sparks into new words with **Stardrift**. Blood adds a liquid underline and a falling bead with **Capillary**. Both fonts are bundled for offline use. Only the final transcript is delivered.
- Voice activity detection runs on the Intel NPU. It rejects recordings without sustained speech and trims long silences at either end while keeping half a second of context.
- Fixed a context scoring bug that could change an unrelated word when you supplied recognition terms.

**Upgrading from 0.2.0:** After installing the public Arch package, run `lulabye-setup` as your desktop user to prepare the new voice activity model. The launcher now prompts you if that model is missing.

## 0.2.0 — 2026-12-31

[GitHub release](https://github.com/splaice/lulabye/releases/tag/v0.2.0) · Arch package `0.2.0-1`

- Moved dictation and file transcription to a compiled Blood driver. The command and Omarchy provider now share the name `lulabye`.
- Added optional `[context]` terms in `vocabulary.toml` to help choose between competing recognition results. The list is empty by default.
- Offered a public Arch package alongside the per-user tarball. `lulabye-setup` prepares models separately for each desktop user, so they survive package upgrades and removal.
- Added `lulabye --version` and centralized release and Arch package versioning in `VERSION` and `PKGREL`.

## 0.1.0 prerelease, build 66 — 2026-12-23

[Tagged source](https://github.com/splaice/lulabye/tree/c5d8bcf1f532c73a11bcec46ef79703f9b2f4dd1)

- Replaced the C++ runtime with Blood workers for offline English dictation on Omarchy and Hyprland with an Intel NPU.
- Shipped **Fast** for single-model transcription and **Accurate** for voting across three recognizers. Both preserve spoken corrections and hesitations. `--raw` skips punctuation and case formatting.
- Added Dust and Blood recording animations around the focused window.
- Distributed a per-user tarball with an installer that downloads model inputs, compiles the graphs locally and checks both modes before installing the commands.
