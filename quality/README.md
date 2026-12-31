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

## Blood runtime

The first table is historical. The [public installer](../packaging/github/install.sh)
uses [pinned model inputs](../packaging/github/models.py) and builds graphs locally.
The experiments below require saved model predictions and audio fixtures from
development. See [data credits](../NOTICE.md) for transcript sources.

## Phases 55–58

Build and extract using [the runtime instructions](../runtime/README.md).
From the repository root run the following against the extracted executable.

```sh
export PYTHONPATH=runtime
python quality/direct_check.py "$app"
python quality/check_runtime.py "$app"
python quality/requests_bench.py "$app"
for mode in fast accurate; do
  LULABYE_TEST_CANDIDATE="$app" LULABYE_MODE=$mode LULABYE_COMPARE_MODELS=1 \
    LULABYE_CANDIDATE_TIMING=1 python native/wayland.py --candidate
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
`PYTHONPATH=runtime python quality/paired_runtime.py "$old_app" "$app"`
using the extracted phase 54 and 58 launchers. This alternates which build
runs first across the same 20 files, uses each build's packaged vocabulary
and reports medians. It measures cold file CLI calls. Delivery through
a desktop keyboard simulator can take longer, especially for long text.

### Accurate voting in release 65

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
for the first command and the extracted runtime launcher for the second.

```sh
python quality/fixtures.py --holdout
PYTHONPATH=runtime python quality/holdout.py "$app"
```

### Comparing resources in two extracted runtimes

Use the launchers inside the two package trees. For example, from the repo root
after preparing the public fixtures and the extra holdout sample, run

```sh
old="$PWD/.build/lulabye-old/usr/bin/lulabye"
new="$PWD/.build/lulabye/usr/bin/lulabye"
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

### Runtime 66 compared with 65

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

## Same-audio evidence matrix (0.2.0)

The dependency-free harness in [evidence.py](evidence.py) prepares and runs
the same public WAVs through the installed runtime with `--raw`. The committed
[manifest](evidence/manifest.json) and [raw 0.2.0 results](evidence/results-0.2.0.json)
are reproducible from pinned public sources; audio is regenerated under
`.build/quality/evidence/` and is not committed or shipped in the package.

```sh
just evidence-fixtures
just evidence-run
```

The matrix contains 162 rows: 100 technical sentences with explicit target
terms, 20 clean held-out LibriSpeech clips, 20 stationary-noise clips at 10 dB
SNR, 15 MINDS-14 banking requests, three digital-silence clips, two 0.24/0.25 s
speech-fragment boundary clips, and 110 s / 150 s concatenated long-form clips.
The technical set is the first 100 deterministic rows from
[ASR Technical Sentences](https://huggingface.co/datasets/danielrosehill/ASR-Technical-Sentences)
at pinned revision `05399441454f62531bed66717535def05fabe604`
([sources](technical_sources.json), CC-BY-4.0). It is **one speaker, quiet
indoor, read technical sentences** and is not representative of all accents or
agent-directed speech.

### Results against 0.2.0

Cold file-CLI wall time in ms; WER is casefolded and punctuation-stripped.
Peak PSS is sampled process-tree memory for the short runs; the long row is one
accepted 110 s clip. These are file timings, not capture release-to-output or
desktop typing.

| Fixture | Accurate WER | Fast WER | Accurate median / P95 ms | Peak PSS MB |
| --- | ---: | ---: | ---: | ---: |
| Clean held-out, 20 clips / 424 words | 2.36% | 3.77% | 214.6 / 323.1 | 142.8 |
| Noisy hiss/hum, 20 clips / 458 words | 4.15% | 5.24% | 239.2 / 333.8 | 143.5 |
| Conversational MINDS-14, 15 clips / 168 words | 8.93% | 9.52% | 204.5 / 248.2 | 140.1 |
| Technical, 100 clips / 1,280 words | 11.64% | 15.08% | 238.1 / 303.9 | 140.1 |
| Long concatenated, 110 s / 341 words | 2.93% | — | 1,058.4 | 174.6 |

Technical target-term accuracy was **61/101 terms (60.4%)** in Accurate and
58/101 (57.4%) in Fast. The existing guarded explicit-context path was also
run on the same technical clips with each clip's reference `target_terms` as
an oracle `[context] terms` list: it kept **61/101 terms**, changed one clip
(`speaker` → `speeder`), and moved WER from 11.64% to 11.72% (149 → 150 errors).
This is an oracle upper-bound mechanism check, not an automatic extraction
result, and it does **not** reach the G005 ≥25% relative terminology-error
target. The plan's TinyASR comparison was deliberately not run in M005.

### Boundary and failure cases

- **Silence:** 1 s, 3 s and 8 s digital silence were all rejected (0 accepted,
  exit 1); no false accepts were observed.
- **Boundary:** a highest-energy 0.25 s public speech fragment was accepted;
  0.24 s was rejected. Boundary clips are speech fragments and recorded as
  observed behavior rather than a WER target.
- **Long-form:** the 110 s clip was accepted at 2.93% WER; the 150 s clip was
  rejected, matching the documented 120 s input limit. Long holds beyond
  120 s remain unimplemented.
- **Context guard:** the one oracle-context change in the published 0.2.0
  record was an unrelated word substitution, not a target-term rescue. The
  cause was the guard using Medium's raw argmax as its baseline instead of the
  normal selected candidate; it is fixed in the working tree and covered by
  Python/Blood regression tests. A rebuilt-driver rerun left all 100 technical
  clips unchanged (0 changed clips, WER 11.64%, 61/101 terms). Rebuild and
  re-release the package before refreshing the public evidence JSON.

The raw results include per-clip hypotheses, source references, input SHA-256
digests, runtime version/commit, binary and model-manifest SHA-256 digests,
CPU model, methodology and limitations. Because the technical corpus is
single-speaker and the hotword list is oracle-derived, these numbers are a
regression and feasibility screen, not an independent population estimate.

## VAD prototype (M006)

`vad.py` is a research prototype, not production runtime code. It pins
[Silero VAD](https://github.com/snakers4/silero-vad) revision
`446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4` (model SHA-256
`f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31`, MIT),
extracts the 16 kHz branch, fixes input `[1,576]` and state `[2,1,128]`, and
runs it on the local Intel NPU through the local OpenVINO SDK. Raw results are
in [evidence/vad-results.json](evidence/vad-results.json).

```sh
PYTHONPATH=quality .build/quality/env/bin/python -B quality/vad.py \
  --device NPU --app /usr/bin/lulabye \
  --out quality/evidence/vad-results.json
```

The prototype rejected digital silence (3/3) and synthetic white noise (2/2),
but false-accepted a 224 ms synthetic hum burst (1/6 non-speech) and naive
0.5-threshold edge trimming regressed technical WER from 11.64% to 12.81% (52
changed clips). On the long fixture it found 30/37 pause segments versus 16/22
energy chunks, with left-context boundary WER not yet evaluated. It is
**not integrated into production**; see the M006 finding for gates and next
steps.

## Refined VAD policy (M007)

`vad_refine.py` evaluates the refined prototype policy and writes
[evidence/vad-refined-results.json](evidence/vad-refined-results.json):

```sh
just vad-refine
```

- Rejection requires probability >=0.5 sustained for **~256 ms** (8 frames).
  Result: **0/6 false accepts** on digital silence, white noise and hum; **0
  speech rejects** across all 155 speech clips.
- Trimming only removes leading/trailing silence **>=1.0 s** and keeps **0.5 s**
  context. Result: overall WER 8.283% -> 8.197%; clean/noisy unchanged,
  conversational 8.929% -> 7.738%, technical unchanged at 11.641% (8 changed
  clips across all speech). No WER regression.
- Pause cuts use active runs padded **0.1 s** (unpadded cuts regress). Padded
  VAD cuts beat current energy chunking on both long fixtures: 110 s 2.933% ->
  **2.346%**, 150 s 2.826% -> **2.391%**. Repeated NPU run difference was 0.0;
  NPU/CPU prototype parity differed on one clip (max probability 0.428), which
  matters only if CPU fallback is considered.

This clears the prototype regressions and supports inclusion, subject to
production worker RSS/preload/P95 and packaging/license gates in M007's
finding. No production runtime code changed yet.

## Production VAD integration (M008)

The refined rejection + conservative edge-trimming subset is now integrated in
the production Blood runtime (`runtime/vad_worker.blood`, `npu/level_zero.blood`,
`runtime/blood/driver.blood` and worker trim handling). File and capture
requests run one NPU Silero VAD pass; capture streams audio to a preloaded VAD
worker and overlaps speculative ASR, rerunning on trimmed bounds only when
conservative long-edge trimming changes them. Pause-cut segmentation remains a
deferred flag path.

Verification: 68 Python tests passed; `just verify` 4/4 Local PASS; public
`test-install` passed with 7 model blobs; bounded capture replay stayed within
long latency/memory limits (see M008 finding). Technical Fast WER moved by +2
errors on the single-speaker technical corpus and the full G002/G003 matrix
refresh remains before release. See [M008 finding](../.agents/research/findings/M008-vad-integration.md).
