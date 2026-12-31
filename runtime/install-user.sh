#!/usr/bin/env bash
# Development-only side-by-side test install into XDG_DATA_HOME. Normal
# installation uses the Arch package, which installs the runtime under /usr.
# Keep the stable package intact.
set -euo pipefail
src=${1:?Pass the extracted usr/lib/lulabye directory}
version=$(<"$src/VERSION")
target="${XDG_DATA_HOME:-$HOME/.local/share}/lulabye-$version"
bin="$HOME/.local/bin"
adapter=omarchy-dictation-lulabye
[[ $(omarchy default dictation) == lulabye ]]
[[ ! -e $target && ! -L $target ]]
for cmd in lulabye "$adapter"; do
  [[ -x "$src/$cmd" && ! -e "$bin/$cmd" && ! -L "$bin/$cmd" ]]
done
mkdir -p "$bin" "$(dirname "$target")"
cp -rLT "$src/." "$target"
cp -r "$src/../../share/licenses/lulabye" "$target/licenses"
for cmd in lulabye "$adapter"; do
  ln -s "$target/$cmd" "$bin/$cmd"
  [[ $(command -v "$cmd") -ef "$target/$cmd" ]]
done
omarchy dictation use lulabye
[[ $(omarchy default dictation) == lulabye ]]
echo "To roll back, run omarchy dictation use lulabye"
