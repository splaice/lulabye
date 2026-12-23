#!/usr/bin/env bash
# Install an extracted preview for this account. Keep the stable package intact.
set -euo pipefail
src=${1:?Pass the extracted usr/lib/lulabye-preview directory}
target="${XDG_DATA_HOME:-$HOME/.local/share}/lulabye-preview-65"
bin="$HOME/.local/bin"
adapter=omarchy-dictation-lulabye-preview
[[ $(omarchy default dictation) == lulabye ]]
[[ ! -e $target && ! -L $target ]]
for cmd in lulabye-preview "$adapter"; do
  [[ -x "$src/$cmd" && ! -e "$bin/$cmd" && ! -L "$bin/$cmd" ]]
done
mkdir -p "$bin" "$(dirname "$target")"
cp -rT "$src" "$target"
cp -r "$src/../../share/licenses/lulabye-preview" "$target/licenses"
for cmd in lulabye-preview "$adapter"; do
  ln -s "$target/$cmd" "$bin/$cmd"
  [[ $(command -v "$cmd") -ef "$target/$cmd" ]]
done
omarchy dictation use lulabye-preview
[[ $(omarchy default dictation) == lulabye-preview ]]
echo "To roll back, run omarchy dictation use lulabye"
