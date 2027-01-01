---
id: M011-npu-partial
date: 2026-12-31
mandate: M011
status: complete
---

# M011 · NPU partial-text options 1/2 findings

## Measurements

Harness: `quality/partial_research.py` on the prepared local runtime and public
fixtures; raw results in `quality/evidence/partial-research-results.json`.

### Concurrent warm-worker cost

Warm FastConformer/Parakeet workers processing the same 12.8 s public clip
(MODE-3 trim plan, isolated process tree):

| Workers | Peak PSS | Peak anon | Release→output wall |
|---|---:|---:|---:|
| FastConformer only | 125.96 MB | 3.33 MB | 204.8 ms |
| FastConformer + Parakeet | 123.83 MB | 3.33 MB | 278.7 ms |
| FastConformer + Parakeet + extra FastConformer | 123.27 MB | 3.33 MB | 349.9 ms |

The extra worker did not add proportional PSS in this isolated test (shared
and/or reclaimed graph mappings while the NPU serialized execution), but it
added **~71 ms (25%)** to the same clip's concurrent wall time. Real capture
also includes VAD, Medium/ELECTRA, driver and NPU driver allocations; the
current G002 peak headroom is only ~10 MB short / ~23 MB long, so any option-1
addition needs full capture-matrix measurement, not blob-size estimates.

### Rolling-window graph-swap cost

Standalone FastConformer worker per window (stage times include graph import
and inference; graph blobs are 107.7 MB stage0 and 117.7 MB stage1):

| Window | Wall | Stage0 | Stage1 |
|---:|---:|---:|---:|
| 0.261 s | 181.6 ms | 112.4 ms | 61.9 ms |
| 0.5 s | 208.9 ms | 136.6 ms | 65.2 ms |
| 1.0 s | 205.2 ms | 109.6 ms | 61.4 ms |
| 2.0 s | 156.6 ms | 107.9 ms | 57.1 ms |
| 4.0 s | 212.2 ms | 144.8 ms | 59.4 ms |
| 8.0 s | 146.2 ms | 97.9 ms | 43.2 ms |

Each rolling partial update costs roughly 150–215 ms of NPU/graph work even
for sub-second windows. Repeating that every 0.5–1 s consumes 15–40%+ of NPU
duty and contends with final warm predecode.

### Existing streaming chunk availability

`long-110s.wav` (111.05 s) under the current warm streaming chunker produces
16 chunks of 4.74–7.97 s; the first chunk is not complete until **8.25 s** of
recording. Existing chunks therefore cannot produce an early partial; the first
partial from current chunk boundaries would be >8 s, far above the ~300 ms
target.

## Option 1 — resident partial worker / extra graph

**Feasibility:** technically possible to run an extra NPU worker; an isolated
third warm worker added ~71 ms wall on the 12.8 s clip and did not obviously
blow isolated PSS, but real G002 headroom is tiny and NPU contention is real.
If the worker keeps both FastConformer stages or a distinct partial model
resident, additional resident graph pages would likely break the 150 MB short
limit; full capture replay is required before claiming budget compliance.

**Tradeoffs:** best potential latency if both stages are resident and rolling
windows are short (~0.25–0.5 s → ~0.4–0.7 s first partial + contention); highest
NPU contention and memory uncertainty; needs a new partial worker lifecycle and
P003/G002/G003 exception/evidence if default; optional/opt-in only unless full
matrix passes.

## Option 2 — graph-swap / rolling-window reuse

**Feasibility:** no new model/licence and one graph at a time avoids resident
graph bloat, but every window requires stage0/stage1 graph residency swaps and
decode (~150–215 ms per update measured). At 1 s windows first partial is
~1.2 s; at 0.25 s windows ~0.45 s but NPU duty is ~70%+ and final predecode
suffers. Existing 8 s chunks only yield first partial after 8.25 s. Mid-capture
graph swaps in a warm worker also risk delaying warm predecode/release.

**Tradeoffs:** lower persistent memory and no new asset; worse latency and
higher repeated NPU/CPU overhead; complex state/graph lifecycle; best treated
as an opt-in best-effort partial that yields to final decoding, not a default
path.

## Recommendation / decision

Neither NPU option is a clean default under current G002/G003 limits:
- **Option 1** is the only NPU path with plausible ~300–700 ms partials, but
  needs an isolated partial worker plus a full capture PSS/P95/CPU gate; even
  isolated measurement shows ~25% concurrent NPU wall increase.
- **Option 2** is memory-safer and needs no new model, but rolling updates are
  too expensive (~150–215 ms each) and existing chunks are too coarse (8.25 s
  first chunk); only a low-rate/best-effort partial is realistic.

If the project wants true live partials, prototype **option 1 as opt-in** with
a dedicated partial worker and measure the full 1,182-clip capture matrix
before default inclusion. Otherwise keep partial off; animation work should
wait for that resource decision.
