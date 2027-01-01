> For the public Blood binary and setup instructions, see [Installation](../README.md#installation).
> This page describes a separate local Arch test package containing hardware-specific graphs.

# LulaBye English punctuation runtime

Local testing only. Compiled for the development machine's Intel NPU and driver.
The Arch package installs the runtime under `/usr/lib/lulabye`, shared
read-only data under `/usr/share/lulabye` and commands under `/usr/bin`.
`runtime/install-user.sh` is only a developer side-by-side override in
`~/.local` so the stable system provider can remain installed; it is not the
package installation layout.
This package includes NVIDIA FastConformer and Parakeet 110M from csukuangfj's
sherpa-onnx conversions alongside Medium. See quality/README.md for the exact
source revisions, conversion steps, test inputs and model preparation.

## Try it without installing

From the repo root after building the local archive, run

```sh
mkdir -p .build/lulabye
bsdtar -xf dist/lulabye-0.2.0-2-x86_64.pkg.tar.zst -C .build/lulabye
app="$PWD/.build/lulabye/usr/bin/lulabye"
"$app" file .build/quality/audio/237-134500-0027.wav
"$app" file .build/quality/audio/237-134500-0027.wav --mode accurate
```

Fast is the default. Accurate votes across FastConformer, Parakeet and
Medium. FastConformer anchors word alignment and breaks ties. The first
two workers preload during recording. They take turns importing graphs and
release clean file pages after each import. Inference can still overlap.
On short clips Medium starts only if the two disagree on words. For roughly
eight seconds or more of PCM audio, it starts alongside them to limit delays.
The driver skips ELECTRA when the two agree or when it can prove every
Medium alternative yields identical words and punctuation. The
ELECTRA worker batches 8 by 48 tokens and uses Level Zero directly. All
inference runs locally on the Intel NPU. A single Silero VAD pass runs first
on the NPU: it rejects silence/noise without sustained speech and trims only
very long leading/trailing silence while preserving 0.5 s context. The
package leaves shortcuts alone.

During capture, a separate FastConformer worker produces live partial text
for the overlay animation through the shared level pipe (or to
`LULABYE_PARTIAL_LOG` when set). It is killed at release and never affects
the authoritative transcript path; worker or pipe failure is ignored. Set
`LULABYE_PARTIAL=0` only for comparison measurements or debugging.
Set LULABYE_MODE=accurate or pass --mode accurate on the command that
starts capture. The foreground commands hold, toggle, start and stop
share the stable worker's runtime locks. Run start in the background
and stop in another shell for clipboard output. Use --type on the
starting command for focused-window delivery. Audio stays in anonymous memory.
Use 16 kHz mono input, 0.25 to 120 seconds.

Both modes preserve the recognized words. Sentence case and punctuation
are cleaned up only if the word sequence stays intact. Use --raw to
keep the model punctuation as well.
Accurate combines three hypotheses. Fast returns FastConformer's text.
The speaker's hesitations, corrections and phrases like “new paragraph”
are ordinary words. Recognition can still miss or mishear words.

## Rebuild and verify

The local package includes the pinned Silero VAD graph at `vad/model.blob`;
public setup downloads the pinned MIT model source and compiles it locally for
the NPU. Use the pinned graphs in runtime/models.sha256 and the existing Blood
SDK, context lexicon and lulabye-dust build. Run bash runtime/build.sh then
extract as above. Only the model artifacts matching this local build
are accepted. Recompile and review hashes for a different driver.

```sh
export PYTHONPATH=runtime
python -m unittest discover -s quality
python quality/punctuation.py
python quality/check_runtime.py "$app"
for mode in fast accurate; do
  LULABYE_TEST_CANDIDATE="$app" LULABYE_MODE=$mode python native/wayland.py --candidate
done
```

These tests use saved public fixtures. The paired comparison uses the
first 20 shared clips and manually added punctuation in quality/punctuation.txt.
Case, quotation marks and apostrophes are outside punctuation F1. Each aligned
word position scores one trailing comma, period, question mark or exclamation
mark. A mismatched mark incurs a miss and a false positive. Additional and
deleted words also contribute their marks. WER separately ignores case
and punctuation but counts changes such as “ten” to “10”. The reference
is subjective and the clips overlap development. This is a regression
check, not an independent estimate of dictation quality.

## Daily use

The Omarchy adapter defaults to Accurate and types into the focused window.
The separate launcher defaults to Fast. For normal system installation, install the built package with
`sudo pacman -U dist/lulabye-0.2.0-2-x86_64.pkg.tar.zst`.
To test side by side with the stable package, the developer-only
`bash runtime/install-user.sh .build/lulabye/usr/lib/lulabye`
copies a private runtime into `~/.local/share/lulabye-0.2.0` and adds two
commands in `~/.local/bin`, selecting lulabye. Switch back with
`omarchy dictation use lulabye`. The standalone stable launcher and any
bindings that invoke it directly are unchanged.

The ELECTRA Small discriminator from google/electra-small-discriminator
uses the model and vocabulary prepared in quality/README.md. The archive
is local to this machine. Do not redistribute it.

## Optional formatting

Only an explicit CLI option such as `--style prose`, `--style chat`,
`--style email` or `--style code` enables the old formatter and reads
vocabulary replacements. `--raw` always wins. The default ignores previous
style settings and vocabulary files, including for the Omarchy shortcut.

Optional explicit recognition terms can be listed under `[context]` in the
user vocabulary file (`terms = ["GitHub", "OpenAI"]`, at most 32 printable
terms of 64 characters). They bias guarded candidate selection only; they never
rewrite recognised words and the default remains empty.

To update an active per-user runtime, run
`bash runtime/upgrade-user.sh .build/lulabye/usr/lib/lulabye`.
The previous install remains on disk. Use
`bash runtime/upgrade-user.sh --rollback` to point both commands back to it.

Set LULABYE_TEST_VERBATIM=1 for the private Wayland test to check the
exact text received from a replayed recognition result.
