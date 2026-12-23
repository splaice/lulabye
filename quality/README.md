# English model comparison

The packaged Medium model reduced word errors from 326 to 233 on 5,859 words of read speech. This is a 28.5% relative reduction. Test and validation samples have disjoint speakers. The second set was scored after model selection and the boundary and FFT fixes.

| Sample | Words | 0.1.0-9 Small | 0.1.0-10 Medium |
|---|---:|---:|---:|
| Test clean | 1,914 | 69 | 49 |
| Test other | 1,168 | 88 | 59 |
| Validation clean | 1,736 | 78 | 57 |
| Validation other | 1,041 | 91 | 68 |
| Combined WER | 5,859 | 5.56% | 3.98% |

Each split pair contains 146 clips from 73 readers. A paired reader bootstrap with 10,000 resamples gave 95% intervals for the WER reduction of 0.92–2.34 percentage points on test and 0.95–2.23 on validation. These estimates concern these public audiobook samples. They do not measure live speech, technical vocabulary, punctuation or formatting.

With permission we sent only the first 20 public test clips to Superwhisper Cloud (sv-1). On those 406 words Small made 22 errors, Medium made 18 and Cloud made 8. The Cloud CLI reported identical normalized scores for raw and final text. This comparison does not cover Superwhisper offline. The automated checks run locally.

## Reproduce from the project root

Use Linux x86-64, FFmpeg, Python 3.12, uv, just, the Intel NPU and both trusted archives with their matching checksums in dist. Disk use for the four source splits is about 1.35 GB plus the decoded clips. The [LibriSpeech data](https://huggingface.co/datasets/openslr/librispeech_asr) is pinned by revision and SHA-256. Fixtures and transcripts stay under .build/quality.

```sh
just quality-fixtures
just quality-release
just quality-validation
just blood-upgrade-timing
```

For each reader take the two lowest SHA-256 hashes of utterance IDs. Alternate clean and other in reader ID order until one split ends. Compare fresh processes on the same verified mono 16 kHz WAV, alternating package order. Count substitutions, insertions and deletions with unit cost. Normalize each side to lowercase ASCII alphanumeric words, joining apostrophes and splitting other punctuation. Count total edits divided by total reference words. A failed invocation fails the run. Speed and RSS vary by machine.

After `just package-blood` and fixture preparation, run `just quality-candidate medium`, `just quality-candidate half-medium` or `just quality-candidate medium-int8` for exploratory runs. Source weights and IR have separate pins. The Large INT8 case is a negative test. Its 289.9 MB native graph exceeds the worker limit and it uses a different vocabulary. The original candidate comparison preceded the final preprocessing adjustments.

| Medium export | Graph MB | Test errors | Median file ms |
|---|---:|---:|---:|
| Standard | 76.1 | 108 | 81.6 |
| FP16 weights | 75.4 | 109 | 79.4 |
| INT8 | 86.0 | 119 | 287.3 |

The standard floating-point export won on total errors. The FP16 result is only one error away. Intel chooses internal precision. The local package uses a direct Level Zero graph. Peak two-minute worker RSS in the private package test was 97.6 MB. External driver memory, helpers and offline compilation are excluded. Intel package energy counters were restricted to root during benchmarking.

An isolated rerun of six alternating pairs in private Sway measured release-to-text medians of 131.2 vs 142.9 ms on 1.5 s and 178.6 vs 188.3 ms on 3 s for Small vs Medium. On 7 s the result was 357.1 vs 326.9 ms, with 65 vs 55 typed bytes. Each model must deliver its own exact formatted file transcript. Timing under concurrent NPU workloads is more variable.

The opt-in comparison used 20 public WAVs with Superwhisper Cloud. `python3 quality/formatted.py` checks the package with default formatting against that existing local result file, when available. It performs no cloud calls. On the clean subset both systems made four normalized word errors in 241 words. On the harder subset Medium made 14 and Cloud made four in 165 words. Default formatting left Medium’s normalized error count unchanged.

## Optional English lexicon experiment

The desktop worker defaults to greedy decoding. Set `LULABYE_DECODE=lex` and
`LULABYE_WORDS` to a sorted LF-delimited spelling file (at most 2 MiB).
An absent file in this mode fails the request. The experiment uses 124,926
spellings from CMUdict. Keep the generated license beside the dictionary.

When a chunk contains an unknown word, the worker revisits its existing NPU
scores with a six-prefix CTC beam. It accepts the first candidate with at least
5% of the leading prefix mass that replaces one or more unknown words with
known spellings, preserves every other word and keeps the same word count.
This can still change a rare name or technical term. It cannot repair a
substitution between two known words.

From the project root with the Medium graph and tokens in ctc and the
original test and validation manifests prepared, run the following in Bash.

```bash
just blood-desktop
q=.build/quality
uv pip install --target "$q/dict" --no-deps cmudict==1.1.1
python3 quality/lexicon.py "$q/dict/cmudict/data" "$q/lex/words"
export LULABYE_WORDS="$PWD/$q/lex/words"
uv run --python 3.12 --with pyarrow==27.0.0 python quality/fixtures.py --extra
uv run --python 3.12 --with pyarrow==27.0.0 python quality/fixtures.py --validation --extra
python3 quality/stress.py mix
for split in '' validation- extra- validation-extra- stress- validation-stress-; do
    LULABYE_DECODE=greedy python3 quality/stress.py control ./lulabye-desktop "$split"
    LULABYE_DECODE=lex python3 quality/stress.py strict ./lulabye-desktop "$split"
    python3 quality/compare.py "${split}control" "${split}strict"
done
# Optional, requires the existing cloud.json. This never uploads audio.
python3 quality/paired.py ./lulabye-desktop
```

| Sample | Words | Medium errors | With lexicon |
|---|---:|---:|---:|
| Original recordings | 5,859 | 233 | 221 |
| Additional recordings from the same readers | 5,883 | 250 | 239 |
| All 584 recordings | 11,742 | 483 | 460 |
| Separate 10 dB noise probes | 3,076 | 208 | 197 |
| Saved Cloud subset of original recordings | 406 | 18 | 16 |

The combined reduction was 0.196 percentage points (95% paired reader
bootstrap interval 0.10–0.30). This is exploratory because the selection
clips informed the rule. The 160 noise probes reuse 80 sentences. The
saved Cloud result was 8 errors. No Cloud result exists for the larger set.
Only the first 20 original test clips match Cloud. Ignore the generic
`paired20` label from score.py for other manifests.

## Context scoring on the NPU worker

Set `LULABYE_DECODE=context` and point `LULABYE_CONTEXT` at the generated
table. The decoder keeps 24 prefixes and considers six nonblank extensions
per frame. It uses one acoustic pass and no external service. Greedy stays
the default. The installed 0.1.0-10 package predates this experiment.

Use the previous section to prepare CMUdict, the desktop binary, control
results and manifests. Run these commands from the project root.

```bash
q=.build/quality
uv pip install --target "$q/lm" --no-deps symspellpy==6.9.0
export LULABYE_CONTEXT="$PWD/$q/lex/context"
python3 quality/context.py "$q/dict/cmudict/data" "$q/lm" "$LULABYE_CONTEXT"
export LULABYE_CHECK_BUDGET=1
for split in '' validation- extra- validation-extra- stress- validation-stress-; do
    LULABYE_DECODE=context python3 quality/stress.py contextual ./lulabye-desktop "$split"
done
python3 quality/compare.py control contextual --combined
python3 quality/compare.py strict contextual --combined
# Same search and word scores with the adjacent pairs removed
grep -v ' ' "$LULABYE_CONTEXT" > "$q/lex/unigram"
for split in '' validation- extra- validation-extra-; do
    LULABYE_CONTEXT="$PWD/$q/lex/unigram" LULABYE_DECODE=context \
        python3 quality/stress.py unigram ./lulabye-desktop "$split"
done
python3 quality/compare.py unigram contextual --combined
# Optional local timing and comparison using an existing cloud.json
LULABYE_WORDS="$PWD/$q/lex/words" python3 quality/paired.py ./lulabye-desktop
```

The builder verifies the source hashes and copies the licenses alongside
the 4,744,724-byte table. Keep these files together. The table contains
153,577 spellings and 242,342 adjacent pairs. Its first line is LBC1.
Subsequent lines contain an ASCII score byte starting at A for zero, then
a lowercase key, sorted by key. The worker checks the header, trailing
newline and 8 MiB size limit. Use only trusted generated tables.

Each chunk starts with greedy as the fallback at zero. Candidate scores
start with the log of their CTC mass relative to the best beam prefix.
Reject values below −4, word count changes and increases in unknown words.
Each unknown word removed adds 2 in place of frequency scoring. Otherwise
add the change in summed word and pair scores divided by 20. Word scores
are rounded log2 counts minus 16, floored at zero. Each listed adjacent
pair scores 10. Only a positive gain changes the transcript.

| Sample | Greedy | Lexicon | Words only, width 24 | Context, width 24 |
|---|---:|---:|---:|---:|
| Selection, 146 clips | 108 | 100 | 96 | 93 |
| Remaining 438 clips | 375 | 360 | 353 | 353 |
| All 584 clips | 483 | 460 | 449 | 446 |
| Saved Cloud subset | 18 | 16 | 15 | 15 |

Counts are word errors. The 20 Cloud clips are part of selection. Cloud
made 8 errors. We used the first 146 clips to choose weights. The paired
reader bootstrap interval for the gain from adding word pairs was −0.01
to +0.06 percentage points. This experiment does not establish a benefit
from pairs on unseen recordings. The 160 separate noise probes gave 197
errors for both lexicon and context, compared with 208 for greedy.

## Neural rescoring experiment

The benchmark scores public CTC alternatives with [ELECTRA Small](https://huggingface.co/google/electra-small-discriminator/tree/fa8239aadc095e9164941d05878b98afe9b953c3).
It runs outside the installed product. The temporary Blood probe emits candidates
for the hashed fixtures, and only its diagnostic copy allows allocations for
formatting scores. It checks every transcript against the normal context worker.
No private audio or live microphone is used. Keep the generated files local.

First reproduce the context results above. Use Python 3.12 with the local
OpenVINO SDK and NumPy. Model preparation requires network access. All
inference runs locally on the Intel NPU. Recompile the graph for the target driver.

```bash
set -e
q=.build/quality/electra
mkdir -p "$q"
rev=fa8239aadc095e9164941d05878b98afe9b953c3
for f in vocab.txt flax_model.msgpack; do
    curl -fsSL "https://huggingface.co/google/electra-small-discriminator/resolve/$rev/$f" -o "$q/$f"
done
uv pip install --target "$q/lib" --python 3.12 --no-deps msgpack==1.1.2
export PYTHONPATH="sdk/python:$q/lib:quality"
export LD_LIBRARY_PATH=sdk/runtime/lib/intel64:sdk/runtime/3rdparty/tbb/lib
uv run --python 3.12 --with numpy==2.5.5 python quality/electra_graph.py
g++ -std=c++17 -O2 -Isdk/runtime/include quality/electra.cpp -Lsdk/runtime/lib/intel64 -lopenvino -o "$q/infer"
python3 quality/neural.py probe
python3 quality/neural_candidates.py
python3 quality/neural.py select
python3 quality/neural.py evaluate
uv run --python 3.12 --with pyarrow==27.0.0 python quality/fixtures.py --fresh
uv run --python 3.12 --with pyarrow==27.0.0 python quality/fixtures.py --validation --fresh
python3 quality/neural_candidates.py --fresh
python3 quality/neural.py fresh
python3 quality/test_neural.py
python3 quality/compare.py contextual neural --fresh
python3 quality/compare.py contextual neural --combined --fresh
# Optional, verifies the saved Cloud comparison for the first 20 clips only
python3 quality/neural.py timing
```

The scorer ranks only the existing equal-word-count candidates in each
chunk. For each word it averages replacement logits over WordPiece tokens.
It subtracts 0.4 times the sum of word averages from the previous score.
We selected this weighting on 146 clips. If any alternative exceeds 46
pieces, keep the previous choice for the entire chunk. None exceeded the
limit in these tests. The optional guarded variant rejects an edit to an
unlisted word or a drop of more than five frequency bins.

| Word errors | Context | Neural | Guarded |
|---|---:|---:|---:|
| Existing 584 recordings | 446 | 432 | 441 |
| Fresh 292 recordings | 243 | 236 | 238 |
| All 876 recordings | 689 | 668 | 679 |
| Separate 160 noise probes | 197 | 188 | 186 |
| Shared 20 clips, Cloud scored 8 | 15 | 14 | 14 |

The fresh clips are the fifth and sixth recordings per reader in hash order.
The 95% paired reader interval for improvement on these 6,147 words was
−0.07 to +0.32 percentage points. All 876 clips include the selection sample.
The unguarded model introduced fragments such as “hu” for “whole”.
The guard reduced these mistakes at a cost on the original recordings.

On the shared sample, guarded rescoring added a median 6.8 ms with a warm
helper and 49.0 ms with a fresh process for each request. This excludes
acoustic decoding, table preparation and desktop delivery. A helper holding
both model requests peaked at 123.7 MB while running the discriminator.
This excludes Python and driver memory and does not measure a deployed worker.

## Two-stage acoustic workers and word voting

These are file-only research workers. The installed desktop worker still
requires the original 80 × 800 input and 200 × 1,025 output. Both candidates
use 80 mel bands, eightfold time reduction and their own punctuation and case
tokens. Each graph pair occupies 225.4 MB on disk. Blood runs the first eight
encoder blocks for all chunks, releases the first graph, then runs the remaining
nine blocks and CTC head. Only the 100 × 512 hidden states and frame counts
cross stages. Each native graph stays under 128 MiB. Use only trusted graphs
and matching vocabularies generated together for the local driver.

Prepare the previous sections first, including the six public manifests,
noise probes and saved neural results. The following Bash commands require
the local SDK, Blood tools and Intel NPU. The download step pins both exports.
The graph script verifies SHA-256 before reading either ONNX file.

```bash
set -e
q=.build/quality
for name in fastconformer parakeet; do
    if [[ $name == fastconformer ]]; then
        repo=fast-conformer-ctc-en-24500
        rev=0c9921d70fbaab6b508023c624197f3924e2b49a
    else
        repo=parakeet_tdt_ctc_110m-en-36000
        rev=3af92f152d32c836acabf38f4c993bc96b80eb2d
    fi
    mkdir -p "$q/$name"
    for f in tokens.txt model.onnx; do
        curl -fsSL "https://huggingface.co/csukuangfj/sherpa-onnx-nemo-$repo/resolve/$rev/$f" -o "$q/$name/$f"
    done
done
export PYTHONPATH=sdk/python:quality
export LD_LIBRARY_PATH=sdk/runtime/lib/intel64:sdk/runtime/3rdparty/tbb/lib
export LULABYE_CHECK_BUDGET=1
just blood-npu-oracle
just blood-desktop
bash quality/acoustic.sh
for name in fastconformer parakeet; do
    uv run --python 3.12 --with numpy==2.5.5 python quality/acoustic_graph.py "$name"
done
bash npu/test_scores.sh
uv run --python 3.12 --with numpy==2.5.5 python quality/acoustic_check.py
python3 quality/test_agreement.py
for split in '' validation- extra- validation-extra- fresh- validation-fresh- stress- validation-stress-; do
    for name in fastconformer parakeet; do
        python3 quality/stress.py "$name-greedy" "$q/$name/worker" "$split"
    done
    python3 quality/agreement.py neural "$split"
done
# Use only with the verified 0.1.0-10 installation.
for split in fresh- validation-fresh-; do
    python3 quality/stress.py release /usr/lib/lulabye/lulabye "$split"
done
python3 quality/compare.py release fastconformer-greedy --combined --fresh
python3 quality/compare.py neural neural-agreement --combined --fresh
# Requires the saved Cloud sample and the two-minute fixture from the earlier tests.
python3 quality/acoustic_timing.py
```

The combined prototype aligns both new predictions to neural-rescored Medium
using word edit distance. At each word and gap, the other two must agree to
override Medium. It operates on normalized benchmark words. Capitalization,
punctuation and desktop delivery are outside the voting experiment. The
20-clip timing check runs the full pipeline from audio, including diagnostic
output, Python coordination, process startup and cold ELECTRA helper loads.

| Word errors | Medium | FastConformer | Parakeet | Medium + ELECTRA | Three models |
|---|---:|---:|---:|---:|---:|
| Initial 584 | 483 | 417 | 540 | 432 | 361 |
| Additional 292 | 264 | 215 | 303 | 236 | 205 |
| All 876 | 747 | 632 | 843 | 668 | 566 |
| Separate noise probes | 208 | 182 | 209 | 188 | 143 |
| 20 shared with Cloud | 18 | 21 | 14 | 14 | 13 |

The 95% paired reader interval for the reduction from neural Medium to voting
was 0.39–0.76 percentage points on 17,889 words and 0.22–0.80 on the
additional 6,147 words. All six clips per reader came from the same 146
readers. We selected the tie-breaking system on the first 146 clips, which
include the 20 Cloud clips. Cloud scored 8 on those clips. The normalized
word metric ignores punctuation and case. No live dictation data was used.

## Phases 55–58

Build and extract using [the preview instructions](../preview/README.md).
From the repository root run the following against the extracted executable.

```sh
export PYTHONPATH=preview
python quality/direct_check.py "$app"
python quality/check_preview.py "$app"
python quality/requests_bench.py "$app"
for mode in fast accurate; do
  LULABYE_TEST_CANDIDATE="$app" LULABYE_MODE=$mode LULABYE_COMPARE_MODELS=1 \
    LULABYE_PREVIEW_TIMING=1 python native/wayland.py --preview
done
```

The direct check compares every word-piece logit with the six previously
saved public ELECTRA score sets. The paired file check runs both modes on
20 audio files and checks the resulting strings against the saved model
outputs passed through the current formatter. File timing includes startup.
The private Sway test simulates an already running microphone with public
PCM. It allows 350 ms of recording for graph loading before releasing the
hold marker and timestamps the first and last bytes in a terminal.

The separate spoken-request comparison uses 15 public US English examples
from [MINDS-14](https://huggingface.co/datasets/PolyAI/minds14/tree/40ce77cb32a384e4d50a568e1ec39ac804019d33).
These are short banking requests about joint accounts, balances and payments.
Some transcripts omit greetings, fillers and follow-up questions. They are
imperfect word references. The punctuation was added by hand before comparing
the responses. The revised question and sentence rules were informed by
this set, so keep the initial and revised results separate.

The comparison script only reads saved Cloud results. It never uploads
recordings. Under .build/quality/requests, refs.json stores pairs of
train row number and original transcript, each NUMBER.wav contains 16 kHz
mono PCM converted with FFmpeg, and each NUMBER.json contains a saved
Superwhisper Cloud result as a JSON string. requests.sha256 fixes the
selected row order and audio digests. The local data is outside version control.

For a paired timing comparison, run
`PYTHONPATH=preview python quality/paired_preview.py "$old_app" "$app"`
using the extracted phase 54 and 58 launchers. This alternates which build
runs first across the same 20 files, uses each build's packaged vocabulary
and reports medians. It measures cold file CLI calls. Delivery through
a desktop keyboard simulator can take longer, especially for long text.

### Accurate voting in preview 65

FastConformer supplies the alignment and breaks ties. Parakeet and
rescored Medium can override a word when they agree. If FastConformer and
Parakeet agree on the word sequence, the driver uses both punctuation
streams and skips ELECTRA. All three acoustic workers still start together.

On the 876 development clips this reduced word errors from 566 to 537
in 17,889 words. After selecting the anchor we evaluated two more clips
per test reader (positions seven and eight in the same hash ordering).
These are unseen utterances from previously sampled readers. Errors fell
from 96 to 89 in 3,272 words, with 11 clips improving and 5 getting worse.
The comparison below runs each recognizer once and scores both voting
rules against the same reference. Use the fixture environment with PyArrow
for the first command and the extracted preview launcher for the second.

```sh
python quality/fixtures.py --holdout
PYTHONPATH=preview python quality/holdout.py "$app"
```

### Comparing resources in two extracted previews

Use the launchers inside the two package trees. For example, from the repo root
after preparing the public fixtures and the extra holdout sample, run

```sh
old="$PWD/.build/preview-65/usr/bin/lulabye-preview"
new="$PWD/.build/preview-66/usr/bin/lulabye-preview"
python quality/resources.py "$old" "$new" --manifest all --log .build/files.jsonl
python quality/resources.py "$old" "$new" --manifest all --replay --log .build/captures.jsonl
```

Each command alternates which version runs first. The log is created exclusively
and contains timing, memory and output digests. A difference in the transcript,
including case or punctuation, stops the run. The full set contains 876 regular
LibriSpeech samples, 160 noisy variants and 146 additional holdout samples.
The noisy variants reuse source sentences. Without a manifest, the script uses
the 20 shared audiobook samples and 15 MINDS-14 requests. Use `--manifest long`
for the two-minute file or `--mode fast` for the single-model path.

The replay uses the actual driver and warm workers with a temporary recorder
and a local copy of cat in place of wl-copy. It writes the public samples as
mono float32 to the same anonymous WAV used in capture. No microphone, keys,
desktop clipboard or cloud service are involved. Release time starts when the
recorder signals completion after 400 ms of preload. It excludes the time to
type into an application. File time includes launching the CLI. CPU time sums
user and kernel time for the child processes, including the replay stubs.
The sampling process is excluded.

Memory is proportional set size (PSS) summed across the living worker tree
every four milliseconds. Report the median of the sampled per-run peaks in
decimal MB. Held memory is sampled just before the simulated release.
Short peaks can be missed. Anonymous PSS is a subset of total PSS. Dropping
clean mappings lets Linux reclaim pages but does not guarantee immediate
eviction from the file cache. These measurements do not include all NPU
driver allocations or measure energy consumption.

### Preview 66 compared with 65

The final Accurate replay run matched all 1,182 v65 transcripts exactly.
Both versions used the same local Intel NPU. Values are medians except for
the 95th percentile row. They describe this machine and the replay method
above. The workloads overlap development.

| Capture replay | 65 | 66 |
| --- | ---: | ---: |
| Sampled peak process tree PSS | 352.36 MB | 139.86 MB |
| Sampled peak anonymous PSS | 31.60 MB | 17.11 MB |
| Process tree PSS during preload | 244.99 MB | 19.24 MB |
| CPU time | 318.98 ms | 254.25 ms |
| Release to output | 209.36 ms | 213.42 ms |
| Release to output, 95th percentile | 313.5 ms | 311.2 ms |

On ten paired replays of the same two-minute fixture, median peak PSS fell
from 398.66 to 176.39 MB and CPU time changed from 416.25 to 414.03 ms.
Median release to output rose from 1,079.55 to 1,114.64 ms. The shorter
samples account for most of the CPU savings.

We compared serial, concurrent and staggered worker starts, graph mapping
options, one or two preloaded workers and several thresholds for requesting
a third vote. Two preloaded workers with serialized graph imports and an
eight-second threshold kept CPU use low while limiting tail latency.
The threshold only controls when Medium starts. The voting rule stays the
same for every duration.
