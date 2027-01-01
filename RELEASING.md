# Releasing LulaBye

This is the packaging and GitHub release runbook for the current runtime.

## Version source

Do not edit version numbers in build scripts or PKGBUILDs. They are templates
rendered from:

- `VERSION` — upstream/project release version (SemVer), currently `0.2.1`.
- `PKGREL` — Arch package revision, currently `1`.
- `packaging/version.sh` — derives all package and release values.

```bash
./packaging/version.sh --check
# VERSION=0.2.1 PKGREL=1 PKGVERSION=0.2.1-1 TAG=v0.2.1
```

For a release:

- bump `VERSION` for a new upstream release;
- bump `PKGREL` for a packaging-only rebuild at the same `VERSION`;
- keep the release tag at `./packaging/version.sh --tag` (`v0.2.1` for this
  release);
- update the release/install examples in `README.md` and `runtime/README.md`
  to the printed tag and package version;
- add a dated entry at the top of [CHANGELOG.md](CHANGELOG.md) with user-visible
  changes, fixes and any upgrade steps. Mark local builds as such until published.
  Keep earlier entries when refreshing `RELEASE_NOTES.md` for the latest release.

## What gets published

| Artifact | Build command | Publish to GitHub? |
|---|---|---|
| `dist/lulabye-<pkgversion>-x86_64.tar.gz` and `.sha256` | `just package` (`packaging/github/build.sh`) | **Yes** — model-free runtime archive and setup tools |
| `dist/public/lulabye-<pkgversion>-x86_64.pkg.tar.zst` and `.sha256` | `bash packaging/arch/public/build` | **Yes** — model-free Arch package |
| `dist/lulabye-<pkgversion>-x86_64.pkg.tar.zst` | `bash runtime/build.sh --reuse-workers` | **No** — private local package containing machine-specific NPU graphs/models |
| `packaging/arch/build-blood` output | `bash packaging/arch/build-blood` | **No** — legacy standalone local package; do not mix with the runtime package |

The public archive and public package deliberately contain no model weights,
tokens, NPU blobs, context data or SDK files. The local `runtime/build.sh`
package does contain prepared model assets and must stay private.

`packaging/arch/public/build` renders its PKGBUILD from
`packaging/arch/public/PKGBUILD` using the version from `packaging/version.sh`
and the checksums of the archive and helper scripts. It requires the model-free
archive in `dist/`; run `just package` first.

## Pre-release checks

Run from a clean checkout on the target x86-64 Omarchy/Intel NPU machine:

```bash
just test
just verify
just release-gates
just test-enforcement
just check-release-evidence
```

Before building packages, confirm the version and check that no model assets
are present in public outputs.

## Build artifacts

```bash
# Public model-free GitHub archive and checksum.
just package

# Public model-free Arch package and checksum (uses the archive above).
bash packaging/arch/public/build

# Verify artifact checksums.
(cd dist && sha256sum -c "lulabye-$(./packaging/version.sh --pkgversion)-x86_64.tar.gz.sha256")
(cd dist/public && sha256sum -c "lulabye-$(./packaging/version.sh --pkgversion)-x86_64.pkg.tar.zst.sha256")

# Confirm public artifacts contain no model assets.
pkgversion=$(./packaging/version.sh --pkgversion)
tar -tzf "dist/lulabye-$pkgversion-x86_64.tar.gz" |
  grep -E '\.(blob|onnx|msgpack)$|(^|/)(context|tokens\.txt|vocab\.txt)$' && exit 1 || true
bsdtar -tf "dist/public/lulabye-$pkgversion-x86_64.pkg.tar.zst" |
  grep -E '\.(blob|onnx|msgpack)$|(^|/)(context|tokens\.txt|vocab\.txt)$' && exit 1 || true
```

Exercise the public package in an isolated pacman root on the NPU machine:

```bash
bash packaging/arch/public/test-install \
  "dist/public/lulabye-$pkgversion-x86_64.pkg.tar.zst"
```

Pass older public packages as additional arguments to test each upgrade to the new version.
The test installs the package, prepares the private user model directory,
checks `lulabye --version`, exercises both speech modes, checks package
replacement and removal, and verifies that user models remain.

For a local hardware-specific package, build and extract separately:

```bash
bash runtime/build.sh --reuse-workers
mkdir -p .build/lulabye
bsdtar -xf "dist/lulabye-$pkgversion-x86_64.pkg.tar.zst" -C .build/lulabye
TMPDIR="$PWD/.build" PYTHONPATH=runtime:quality python3 -B \
  quality/offline_prepared.py ".build/lulabye/usr/lib/lulabye/lulabye"
```

Do not upload the local package from `dist/` or the legacy `packaging/arch`
package.

## Publish a GitHub release

Prerequisites: `git` and an authenticated GitHub CLI (`gh auth status`).
Only publish after the pre-release checks and public package test pass.

```bash
pkgversion=$(./packaging/version.sh --pkgversion)
tag=$(./packaging/version.sh --tag)
version=$(./packaging/version.sh --version)

# Commit the release changes and create the release tag locally.
git add VERSION PKGREL README.md runtime/README.md RELEASING.md CHANGELOG.md RELEASE_NOTES.md
git commit -m "Release $pkgversion"
git tag -a "$tag" -m "LulaBye $version"
git push https://github.com/splaice/lulabye.git HEAD:main "$tag"

# Create the GitHub release and upload only the public assets.
gh release create "$tag" --repo splaice/lulabye --verify-tag \
  "dist/lulabye-$pkgversion-x86_64.tar.gz" \
  "dist/lulabye-$pkgversion-x86_64.tar.gz.sha256" \
  "dist/public/lulabye-$pkgversion-x86_64.pkg.tar.zst" \
  "dist/public/lulabye-$pkgversion-x86_64.pkg.tar.zst.sha256" \
  --title "LulaBye $pkgversion" \
  --notes-file RELEASE_NOTES.md
```

`RELEASE_NOTES.md` is a short record of changes, compatibility notes (NPU
driver/model prep requirements), checksums and the supported install commands.
If `gh` is unavailable, create the release and upload the same four assets in
the GitHub web UI.

After publishing, verify the downloaded assets from a clean directory:

```bash
mkdir -p /tmp/lulabye-release-check
gh release download "$tag" --dir /tmp/lulabye-release-check
(cd /tmp/lulabye-release-check && sha256sum -c ./*.sha256)
```

## Local-only update from source

For development side-by-side installs, the local scripts are:

```bash
bash runtime/install-user.sh .build/lulabye/usr/lib/lulabye
bash runtime/upgrade-user.sh .build/lulabye/usr/lib/lulabye
bash runtime/upgrade-user.sh --rollback
```

These write to `${XDG_DATA_HOME:-$HOME/.local/share}/lulabye-<version>` and
`~/.local/bin`; they are not the package installation layout. Normal users
install the system package and run `lulabye-setup` once per desktop user.
