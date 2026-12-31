#!/usr/bin/env bash
# Install for one user. Do not activate a dictation provider without their choice.
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
root=$(cd "$(dirname "$0")" && pwd -P)
bin="$HOME/.local/bin"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
version=$(<"$root/runtime/VERSION")
dest="$data/lulabye-$version"
commands=(lulabye omarchy-dictation-lulabye)
fail() { echo "LulaBye: $*" >&2; exit 1; }
(( EUID != 0 )) || fail 'Run as your desktop user, without sudo.'
[[ $(uname -sm) == 'Linux x86_64' ]] || fail 'Requires x86-64 Linux.'
for tool in python3 uv curl tar sha256sum ffmpeg pw-record wtype wl-copy; do
  command -v "$tool" >/dev/null || fail "Missing $tool. See README prerequisites."
done
[[ -r /usr/share/sounds/alsa/Front_Center.wav ]] || fail 'Install alsa-utils.'
[[ -r /dev/accel/accel0 && -w /dev/accel/accel0 ]] || fail 'Check Intel NPU access at /dev/accel/accel0. See README.'
[[ ! -e "$dest" && ! -L "$dest" ]] || fail "$dest already exists. See README for reinstalling."
for cmd in "${commands[@]}"; do
  [[ ! -e "$bin/$cmd" && ! -L "$bin/$cmd" ]] || fail "Will not overwrite $bin/$cmd."
done
mkdir -p "$data" "$bin"
work=$(mktemp -d "$data/.lulabye-setup.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cp -r "$root/runtime" "$work/app"
cd "$work"
# The Python-only wheel lacks the compiler used by this driver.
echo 'Downloading the temporary Intel NPU compiler…'
curl -q -fsSL --proto '=https' --retry 3 --retry-all-errors --connect-timeout 30 \
  https://storage.openvinotoolkit.org/repositories/openvino_genai/packages/2026.5.1/linux/openvino_genai_ubuntu24_2026.5.1.0_x86_64.tar.gz \
  -o sdk.tar.gz
echo '82448ac2dd1f89af7e69eb53885ef176ca3aae59e2c23d875fa23271116577b3  sdk.tar.gz' | sha256sum -c -
mkdir sdk
tar -xzf sdk.tar.gz --strip-components=1 -C sdk
uv pip install --target dict --python 3.12 --only-binary :all: --no-deps cmudict==1.1.1 symspellpy==6.9.0
python3 -EBs "$root/tools/context.py" dict/cmudict/data dict app/context
echo '7693b3e555f45930275e2c59a6ec6c8da1d95b4f71719b303a0b7ae0473ec611  app/context' | sha256sum -c -
PYTHONPATH="$work/sdk/python" OPENBLAS_NUM_THREADS=1 \
  LD_LIBRARY_PATH="$work/sdk/runtime/lib/intel64:$work/sdk/runtime/3rdparty/tbb/lib" \
  uv run --no-project --isolated --python 3.12 \
  --with numpy==2.5.5 --with msgpack==1.1.2 --with onnx==1.24.0 python "$root/tools/models.py" "$work/app"
(cd "$work/app" && sha256sum -c models.sha256)
ffmpeg -v error -i /usr/share/sounds/alsa/Front_Center.wav -ar 16000 -ac 1 sample.wav
unset LULABYE_MODE LULABYE_CONFIG LULABYE_DECODE LULABYE_CONTEXT LULABYE_GRAPH_FD
for mode in fast accurate; do
  result=$(app/lulabye file sample.wav --mode "$mode")
  [[ ${result,,} =~ front,?[[:space:]]+cent(er|re) ]] || fail "Unexpected $mode result: $result"
  echo "$mode speech test passed."
done
# Accurate can skip these workers when the other two agree.
app/medium/worker file sample.wav --raw >/dev/null
head -c 1536 /dev/zero | app/electra/infer app/electra/model.blob >/dev/null
mv -T --no-clobber app "$dest"
[[ ! -e app ]] || fail 'Another install appeared during setup.'
for cmd in "${commands[@]}"; do
  ln -sT "$dest/$cmd" "$bin/$cmd"
done
echo "Installed in $dest. Your dictation provider is unchanged."
echo 'To activate, make sure ~/.local/bin is on PATH and run omarchy dictation use lulabye'
