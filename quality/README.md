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
