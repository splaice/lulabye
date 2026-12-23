# LulaBye English punctuation preview

Local testing only. Compiled for the development machine's Intel NPU and driver.
This package includes NVIDIA FastConformer and Parakeet 110M from csukuangfj's
sherpa-onnx conversions alongside Medium. See quality/README.md for the exact
source revisions, conversion steps, test inputs and model preparation.

## Try it without installing

From the repo root after building the local archive, run

```sh
mkdir -p .build/preview-63
bsdtar -xf dist/lulabye-preview-0.1.0-63-x86_64.pkg.tar.zst -C .build/preview-63
app="$PWD/.build/preview-63/usr/bin/lulabye-preview"
"$app" file .build/quality/audio/237-134500-0027.wav
"$app" file .build/quality/audio/237-134500-0027.wav --mode accurate
```

Fast is the default. Accurate votes across FastConformer, Parakeet and
Medium with ELECTRA Small rescoring. Python coordinates concurrent Blood
workers. Each acoustic worker loads its first stage during capture. The
ELECTRA worker batches 8 by 48 tokens and uses Level Zero directly. All
inference runs locally on the Intel NPU. The package leaves shortcuts alone.

Set LULABYE_MODE=accurate or pass --mode accurate on the command that
starts capture. The foreground commands hold, toggle, start and stop
share the stable worker's runtime locks. Run start in the background
and stop in another shell for clipboard output. Use --type on the
starting command for focused-window delivery. Typed paragraphs use a Unicode
paragraph separator (U+2029). Some apps show a space or an unsupported
character instead. Set `paragraph_separator = "space"` to flatten breaks.
Clipboard delivery retains two newlines. Neither mode presses Enter. Audio stays in anonymous memory.
Use 16 kHz mono input, 0.25 to 120 seconds.

Say “new paragraph” between thoughts. The heuristic can misinterpret
literal phrases. --raw skips cleanup, number conversion and vocabulary.
Fast returns its own text. Accurate still projects case and punctuation
onto its word vote. The preview merges the default vocabulary with
$XDG_CONFIG_HOME/lulabye/vocabulary.toml (normally ~/.config/lulabye)
or the file specified by LULABYE_CONFIG.

## Rebuild and verify

Use the pinned graphs in preview/models.sha256 and the existing Blood SDK,
context lexicon and lulabye-dust build. Run bash preview/build.sh then
extract as above. Only the model artifacts matching this local build
are accepted. Recompile and review hashes for a different driver.

```sh
export PYTHONPATH=preview
python -m unittest discover -s quality
python quality/punctuation.py
python quality/check_preview.py "$app"
for mode in fast accurate; do
  LULABYE_TEST_CANDIDATE="$app" LULABYE_MODE=$mode python native/wayland.py --preview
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
The separate launcher defaults to Fast. With the stable lulabye provider
active, install the extracted build for the current account using
`bash preview/install-user.sh .build/preview-63/usr/lib/lulabye-preview`.
This adds two commands in ~/.local/bin and selects lulabye-preview. Switch
back with `omarchy dictation use lulabye`. The standalone stable launcher
and any bindings that invoke it directly are unchanged.

The ELECTRA Small discriminator from google/electra-small-discriminator
uses the model and vocabulary prepared in quality/README.md. The archive
is local to this machine. Do not redistribute it.

## Conversation and styles

Prose cleanup can split a follow-up question after a comma. It removes
hesitations such as “um” and “uh” and handles interrupted pronouns.
Explicit cues such as “I mean”, “make that”, “sorry” and “scratch that”
can replace a single weekday, relative day, color or simple number with
another of the same kind. Names and longer revisions are left alone.
These are English heuristics. Use --raw for verbatim recognition or put
`remove_fillers = false` or `self_correct = false` before [replacements]
in the vocabulary file to disable either rule.

Select a style with --style, LULABYE_STYLE or the top-level style setting,
in that order of precedence. The default is prose. Chat omits the final
period on a short message. Email separates a named greeting and sign-off
when the model supplies the punctuation and name capitalization. Code
turns spoken underscore, dot, slash, dash, open paren and close paren
into symbols. It skips prose punctuation and speech repairs. It cannot
recover exact identifier casing. Styles are explicit and use no window
inspection. Clipboard output preserves new paragraphs.

To update an active version 62 user preview, run
`bash preview/upgrade-user.sh .build/preview-63/usr/lib/lulabye-preview`.
The previous install remains on disk. Use
`bash preview/upgrade-user.sh --rollback` to point both commands back to it.


## Phase 63

After a clear appointment time, “Actually. Make that four.” updates the
hour in the preceding sentence. This leaves ambiguous times unchanged.
Set `self_correct = false` to disable it. The formatter also handles
spoken hundreds, some split questions and hesitation uses of “ah”.
Set `repair_spelling = false` to disable the spelling rules. They use
nearby technical terms for ambiguous initials and can still guess wrong.
All these settings belong above the vocabulary's [replacements] table.
Use --raw for text without formatter edits.

Run `PYTHONPATH=preview python -m unittest discover -s quality` to include
the seven phase 63 text cases. Set LULABYE_TEST_PARAGRAPHS=1 in the
private Wayland test to replay a spoken paragraph command and check
the exact UTF-8 delivered to the terminal.
