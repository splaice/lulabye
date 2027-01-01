---
id: M012-npu-partial-prototype
date: 2026-12-31
mandate: M012
status: complete
---

# M012 · Opt-in NPU partial worker prototype findings

## Prototype

Implemented an isolated Blood worker (`runtime/partial_worker.blood`, built with
`npu/build.sh partial` to `.build/runtime-partial`). It keeps FastConformer
stage0 and stage1 resident, reads raw f32 PCM from stdin, and every step runs
the current prefix/sliding window (max 8 s) through stage0+stage1 greedy CTC,
printing `partial <text>` updates. Defaults: step/min 4000 samples (250 ms),
window 128000 samples (8 s); `LULABYE_PARTIAL_STEP`/`MIN`/`WINDOW` override.

Harness: `quality/partial_prototype.py`; raw report
`quality/evidence/partial-prototype-results.json`. Pacing was real-time 20 ms
PCM chunks (no driver/animation/default-path changes).

## Results

### Latency and updates (step 250 ms)

| Clip | Category | Duration | First partial | Updates |
|---|---|---:|---:|---:|
| clean-1995-1837-0018 | clean | 12.8 s | 540 ms | 48 |
| clean-1998-29454-0036 | clean | 4.2 s | 800 ms | 14 |
| noisy-hiss-1995-1836-0011 | noisy | 4.7 s | 320 ms | 18 |
| conv-0 | conversational | 10.8 s | 2360 ms | 33 |
| tech-20261119T135137Z_zuc5f5 | technical | 8.2 s | 440 ms | 29 |
| tech-20261120T145237Z_o3341x | technical | 6.2 s | 1320 ms | 19 |

Cadence tradeoff on the 8.2 s technical clip:

| Step | First partial | Updates | Peak RSS | Note |
|---:|---:|---:|---:|---|
| 125 ms | 301 ms | 56 | 127.0 MB | meets ~300 ms first-visible, 81% of nominal update cadence |
| 250 ms | 480 ms | 29 | 127.3 MB | ~88% update cadence; good balance |
| 500 ms | 1020 ms | 15 | 126.9 MB | coarse |

First updates are often short fragments (`here`, `ah`, `for`, `the`, `.`),
becoming useful words/phrases after ~0.8–1.8 s depending on leading
silence/onset. Short clips ended with 0–4 word errors against reference; the
>8 s clips lost earlier words in the last partial because the worker keeps only
the last 8 s window (16 errors on 12.8 s clean, 11 on 10.8 s conv). Long-form
partial needs cumulative/overlap merging before production.

### Memory and contention

- Partial worker peak RSS ~**127 MB** in every clip (both FastConformer stages
  resident). Sampled PSS ranged ~84–124 MB due to page reclaim/sampling.
- Paired warm-worker concurrency test (3 repeats, page cache warmed): partial
  enabled gave total peak PSS **130.48 MB** vs **130.38 MB** without partial;
  final wall was noisy (198.7 vs 319.2 ms median) because the partial warms
  shared FastConformer page cache. Do not use that wall as an NPU-contention
  metric.
- M011 extra-FastConformer-worker test remains the better contention signal:
  an extra active FastConformer worker added ~**71 ms (~25%)** to concurrent
  final-worker wall on a 12.8 s clip. Partial during long streaming predecode
  will compete for NPU time; full capture matrix required.
- Isolated overlap did not show simple additive PSS because partial and warm
  FastConformer share the same blob mappings; real G002 includes VAD,
  Parakeet/Medium/ELECTRA and NPU driver allocations. Current short peak is
  139.64/150 MB, so the full capture gate is still mandatory.

## Verdict

**Initial prototype (subsequently adopted as mainline).** It produces live partial
text at ~0.3–1.3 s on speech-start clips with 125–250 ms steps, and isolated
memory overlap is not immediately fatal because of shared FastConformer
mappings. Blockers before production:
1. First partial is often a fragment; meaningful text lags.
2. >8 s clips need cumulative/overlap partial merging (sliding tail currently
   drops earlier words).
3. NPU contention with long streaming predecode, CPU time and full G002/G003
   PSS/P95 budgets are unmeasured; short-limit headroom is only ~10 MB.
4. Driver/dedicated-partial-fd/overlay integration is not wired (animation
   integration intentionally deferred).

Recommended next step: opt-in driver prototype (partial disabled by default,
dedicated partial worker + separate partial fd, partial killed at release,
final transcript path untouched), add long-window accumulation, then run full
1,182-clip capture matrix with partial off/on. Animation integration remains
ready for the end once the producer gate passes.

## Follow-up: cumulative merge + opt-in driver integration

- Partial worker now commits non-overlapping 8 s segments and appends the current
  partial segment, so partial text keeps earlier words on >8 s clips. On the
  same harness, 12.8 s clean last-partial errors fell **16 -> 1** (42/42 words);
  conversation 10.8 s fell **11 -> 9**. First partial times stayed ~0.34–1.34 s
  on speech-start clips (2.38 s on the soft-start conversation clip).
- Driver integration initially used `LULABYE_PARTIAL=1`, now default-on (optional
  `LULABYE_PARTIAL_LOG=path` for prototype observation). Capture spawns
  `fastconformer/partial` with nonblocking PCM pumping, drains partial lines,
  drops partial safely on pipe/worker failure, and kills partial at release
  before VAD/final decoding. Default behavior is unchanged.
- Manual paced capture test produced 15 partial updates and the final
  authoritative transcript remained unchanged; `just test` covers partial
  failure isolation.
- Capture replay submatrix (`resources.py --replay`, validation 20 + long x3,
  same integrated build):
  - short wall off 477–486 ms vs on 468–475 ms (overlapping); peak PSS
    134.7 -> 135.6 MB (+0.9 MB); held/preload 15.7 -> 17.9 MB;
  - long 110 s wall off 1135–1171 ms vs on 1189–1212 ms (+40–70 ms); peak PSS
    180.9 -> 180.9 MB; CPU deltas +65–130 ms.
  These are bounded submatrix numbers (absolute CPU is above release-gate
  medians on this host), so the full 1,182-clip capture matrix with partial
  off/on remains the release gate before default inclusion or animation
  integration.

## Animation integration (complete)

- Driver now owns the overlay process during capture when Wayland is active:
  it spawns `lulabye-dust`, gives record a shared level write fd via
  `LULABYE_LEVEL_FD`, multiplexes partial text frames (`FF 01 len text`) on the
  same atomic-write pipe, clears partial text and closes its copy at release,
  and lets the animation fade during final decoding.
- Record's `indicator` accepts the supplied level fd and falls back to its old
  self-spawned overlay when the driver does not provide one.
- Manual paced capture with a stub overlay confirmed level bytes, partial text
  frames and final transcript together: 14 partial updates, overlay stream
  contained `FF 01` frames, final delivery unchanged.
- Live partial text is now mainline (default-on; `LULABYE_PARTIAL=0` disables
  it for comparison measurements), gated by the full capture matrix below.

## Full 1,182-clip capture matrix (first run — invalid baseline)

The first 2026-12-31 run (`quality/partial_matrix.py`, 1,507.6 s) reported short
CPU 429/586 ms and wall 392/386 ms and was flagged for a baseline discrepancy.
Investigation after reboot found two causes, both fixed in the harness:

1. `quality/partial_matrix.py` passed `key == "on"` as the `replay` flag, so
   partial-off was measured in file mode and partial-on in capture-replay mode
   (visible as off preload `0.0 MB`). Both modes now always use capture replay.
2. The machine came up on battery in the `balanced` power profile
   (`powersave` governor), which roughly triples measured CPU time. Running in
   `performance` restores the earlier baseline. Matrix metadata now records
   `platform_profile` and `cpu0_governor`.

## Full 1,182-clip capture matrix (corrected 2027-01-01)

Reran `quality/partial_matrix.py` with capture replay for both modes on the
same integrated runtime under the `performance` profile (1,182 short fixtures +
10 long pairs, Accurate, alternating partial off/on; 1,557.1 s; raw summary in
`quality/evidence/partial-matrix-results.json`).

| Metric (limit) | Partial off | Partial on | Result |
|---|---:|---:|---|
| Transcript mismatches | — | **0** | pass |
| Peak PSS (≤150 MB) | 131.53 | 131.98 | pass |
| Peak anonymous PSS (≤25 MB) | 10.72 | 10.76 | pass |
| Preload PSS (≤25 MB) | 12.87 | 15.23 | pass |
| Short CPU (≤275 ms) | 239.32 | 250.74 | pass |
| Median release→output (≤300 ms) | 237.76 | 240.41 | pass |
| P95 release→output (≤500 ms) | 343.79 | 344.84 | pass |
| Long peak PSS (≤200 MB) | 178.69 | 178.75 | pass |
| Long CPU (≤450 ms) | 346.61 | 376.19 | pass |
| Long release→output (≤1500 ms) | 1064.03 | 1065.07 | pass |

All nine G002/G003 metrics pass with partial **both off and on**; partial adds
~0.5 MB short peak PSS, ~2.4 MB preload, ~11 ms short CPU, ~30 ms long CPU and
~1–2 ms release latency, with zero transcript differences.

## Verdict (final)

**Adopted as mainline by user approval on 2027-01-01.** The partial worker,
driver integration and animation pipe preserve transcripts and pass the full
capture matrix; live partial text is default-on, with `LULABYE_PARTIAL=0`
remaining only as a comparison/debug switch. Earlier runs without partial also
showed the same profile sensitivity, so G002/G003 evidence runs should require
the `performance` profile (or record the profile) to be reproducible.
