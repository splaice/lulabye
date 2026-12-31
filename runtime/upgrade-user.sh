#!/usr/bin/env bash
# Development-only side-by-side test upgrade in XDG_DATA_HOME. Normal
# installation and upgrades use the Arch package under /usr.
set -euo pipefail
data="${XDG_DATA_HOME:-$HOME/.local/share}"
bin="$HOME/.local/bin"
commands=(lulabye omarchy-dictation-lulabye)
pointer="$data/.lulabye-previous"
src=${1:?Pass the extracted usr/lib/lulabye directory or --rollback}
[[ $(omarchy default dictation) == lulabye ]]
old=$(dirname "$(readlink "$bin/lulabye")")
for cmd in "${commands[@]}"; do
  [[ $(readlink "$bin/$cmd") == "$old/$cmd" ]]
done
if [[ $src == --rollback ]]; then
  [[ -s $pointer ]] || { echo "No previous user runtime recorded." >&2; exit 1; }
  new=$(<"$pointer")
else
  version=$(<"$src/VERSION")
  new="$data/lulabye-$version"
  [[ ! -e $new && ! -L $new ]]
  mkdir -p "$new"
  cp -rLT "$src/." "$new"
  cp -r "$src/../../share/licenses/lulabye" "$new/licenses"
  printf '%s\n' "$old" > "$pointer"
fi
for cmd in "${commands[@]}"; do [[ -x $new/$cmd ]]; done
"$new/lulabye" --help >/dev/null
stage=$(mktemp -d "$bin/.lulabye.XXXXXX")
trap 'rm -rf "$stage"' EXIT
for cmd in "${commands[@]}"; do ln -s "$new/$cmd" "$stage/$cmd"; done
for cmd in "${commands[@]}"; do
  mv -Tf "$stage/$cmd" "$bin/$cmd"
  [[ $(command -v "$cmd") -ef "$new/$cmd" ]]
done
