#!/usr/bin/env bash
# Swap only links owned by the version 63 or 64 preview.
set -euo pipefail
data="${XDG_DATA_HOME:-$HOME/.local/share}"
bin="$HOME/.local/bin"
old="$data/lulabye-preview-63"
new="$data/lulabye-preview-64"
src=${1:?Pass the extracted usr/lib/lulabye-preview directory or --rollback}
if [[ $src == --rollback ]]; then
  previous=$old
  old=$new
  new=$previous
fi
commands=(lulabye-preview omarchy-dictation-lulabye-preview)
[[ $(omarchy default dictation) == lulabye-preview ]]
for cmd in "${commands[@]}"; do
  [[ $(readlink "$bin/$cmd") == "$old/$cmd" ]]
done
if [[ $src != --rollback ]]; then
  [[ ! -e $new && ! -L $new ]]
  cp -rT "$src" "$new"
  cp -r "$src/../../share/licenses/lulabye-preview" "$new/licenses"
fi
for cmd in "${commands[@]}"; do
  [[ -x $new/$cmd ]]
done
"$new/lulabye-preview" --help >/dev/null
stage=$(mktemp -d "$bin/.lulabye.XXXXXX")
trap 'rm -rf "$stage"' EXIT
for cmd in "${commands[@]}"; do
  ln -s "$new/$cmd" "$stage/$cmd"
done
for cmd in "${commands[@]}"; do
  mv -Tf "$stage/$cmd" "$bin/$cmd"
  [[ $(command -v "$cmd") -ef "$new/$cmd" ]]
done
