# LulaBye 0.2.1

LulaBye now shows live text while you dictate. Dust gathers sparks into each new word with **Stardrift**. Blood draws a liquid underline and falling bead with **Capillary**. Both use built-in fonts. The line can change as you speak and clears on release. Only the final transcript goes to the destination.

This release also adds NPU voice activity detection to reject silence and trim long pauses at the beginning and end of recordings. It fixes a case where context scoring could favor an incorrect term.

## Install or upgrade

For x86-64 Omarchy with Hyprland and an Intel NPU. Tested with an Intel Core 5 320 and `intel-npu-driver` 1.39.1. Setup needs internet access, several GB of free space and access to `/dev/accel/accel0`. Dictation runs offline after setup.

**Upgrading from 0.2.0:** finish recording first. After upgrading the public package, run `lulabye-setup` as your desktop user to prepare the new voice activity model. The public package and archive exclude model weights and compiled graphs.

For pacman, download the package and its matching checksum, then run:

```sh
sha256sum -c lulabye-0.2.1-1-x86_64.pkg.tar.zst.sha256
sudo pacman -U ./lulabye-0.2.1-1-x86_64.pkg.tar.zst
lulabye-setup
```

For a per-user installation, follow the [tarball prerequisites and backup steps](https://github.com/splaice/lulabye/blob/v0.2.1/README.md#tarball), then run:

```sh
sha256sum -c lulabye-0.2.1-1-x86_64.tar.gz.sha256
tar -xzf lulabye-0.2.1-1-x86_64.tar.gz
bash lulabye-0.2.1-1-x86_64/install.sh
```

## SHA-256 for the public downloads

```text
d54614d9b34659c71c9d05a167e6e9e9d553629c1c812ff1a71f738779c59e59  lulabye-0.2.1-1-x86_64.pkg.tar.zst
0be2c3b95d72e3e0ede3c0c0c932836c58576670d2c8396f549405de0ffd202e  lulabye-0.2.1-1-x86_64.tar.gz
```
