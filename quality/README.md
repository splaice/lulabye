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
