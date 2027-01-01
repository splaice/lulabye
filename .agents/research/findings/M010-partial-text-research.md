---
id: M010-partial-text
date: 2026-12-31
mandate: M010
status: complete
---

# M010 · Live partial-text implementation research

## Current pipeline constraints

- Capture flows `record` → driver memfd → preloaded `fastconformer`/`parakeet`
  warm workers → optional `medium`/ELECTRA → final formatting/delivery.
- Warm workers load only acoustic **stage0** while recording. Streaming starts
  around 8.25 s of PCM; `stream_chunks` stores hidden states for up to 21
  chunks. Stage1 decoding/CTC happens only after stdin EOF (release). No partial
  text event exists; worker stdout carries only the final transcript.
- FastConformer stage measurements on this host (includes graph import and
  inference): 12.8 s clip stage0 190.7 ms, stage1 119.0 ms; 110 s clip stage0
  379.7 ms, stage1 187.1 ms. Compiled graph blobs are 107.7 MB (stage0) and
  117.7 MB (stage1); each worker keeps one graph resident.
- G002 hard-limit headroom is tiny: short peak PSS 139.64 / 150 MB (~10.4 MB
  free), long 176.5 / 200 MB (~23.5 MB free). Preload PSS 19.24 / 25 MB.
- No partial event contract exists. Overlay M009 already accepts
  `FF 01 len text` frames and renders partial text, but no producer sends them.
- The page's TinyASR CPU reference takes ~12–15 s CPU per 120 s file; G002 long
  CPU limit is 450 ms (baseline 414 ms), so a full-time CPU live-text worker is
  roughly 30x over the long CPU budget unless opt-in and explicitly excepted
  from P003.

## Implementation options

### A. NPU resident partial worker (both graphs / extra graph)

Not budget-compatible with default operation: another stage1 graph or partial
worker overlaps existing warm graphs and is very unlikely to fit the ~10 MB
short peak headroom. Possible only with a P003 exception or major memory
redesign. Not recommended as first path.

### B. NPU graph-swap / rolling-window partial using existing graphs

Reuse FastConformer stage0+stage1 sequentially in a partial path or warm
worker, one graph at a time. No new model/licence and NPU-first, but:
- stage graph import/swap costs ~100–190 ms per switch;
- a rolling 1–2 s window needs repeated graph residency swaps, contending with
  final warm predecode on the same NPU;
- warm workers currently only produce chunks at ~8 s for long audio, so short
  utterances get no live partial before release;
- it requires a new partial event protocol and driver polling anyway.
Could be prototyped as an opt-in experiment, but unlikely to meet the ~300 ms
first-partial target within G002/G003 without significant redesign.

### C. Optional CPU streaming partial worker

A dedicated small streaming recognizer (TinyASR-style or equivalent) reading
the same PCM pump as warm workers, emitting coalesced partial events; final NPU
pipeline remains authoritative and unchanged. Pros: true low-latency partials,
isolated from NPU graph memory, partial failure cannot block final delivery.
Cons/required decisions:
- Needs an explicit **P003 CPU/resource exception** (long CPU budget ~450 ms vs
  multi-second CPU partial; likely opt-in/off by default).
- New model download/packaging (~34 MB TinyASR class), worker binary, network
  setup additions; public archive stays model-free.
- TinyASR upstream licence conflict noted in the plan (Apache-2.0 repo vs
  PyPI GPL-3.0-or-later / third-party terms) must be resolved before shipping
  model assets or code.
- New maintenance/security surface; partial must be killed on release/errors,
  never persisted or typed, and isolated from final transcript path.

### D. Final-text display in the animation (fallback, not live partial)

Driver sends the final transcript to the overlay text channel for the fade
after release. Low risk, no new model/CPU cost, uses the M009 renderer/protocol
already tested, and gives visible text in the animation. It does not improve
perceived first-text latency and should not be labelled live partial text.

### E. Model early-exit/truncated partial graph

No trained early CTC head exists; truncating the 17-block conformer would need
model/quantisation work and accuracy validation. Defer/reject for now.

## Proposed event/transport design (for C or B)

- Partial events are ephemeral and partial-only:
  `partial { text }` replacement updates (optionally stable prefix/tail later);
  final authoritative transcript comes only from the existing pipeline and is
  typed once. Partial text is never typed, persisted, logged or sent anywhere.
- Partial worker gets PCM from the driver's existing capture pump. It emits
  newline-framed updates; driver keeps latest text and writes overlay frame
  `FF 01 len text` at a bounded rate (e.g. <=10 Hz). Driver must make writes
  atomic (<PIPE_BUF) or use a separate partial fd polled by `lulabye-dust`.
- Record currently owns the overlay level pipe. For driver-originated partial
  text, move/multiplex the pipe in the driver: driver creates the pipe, passes
  the write/read fds to record/dust, record writes level bytes, driver writes
  text frames; or add a second partial fd to `lulabye-dust` so the level stream
  remains unchanged. Prefer the second fd for clean separation and zero
  interleaving risk.
- Partial worker has a watchdog/EOF kill; any failure is ignored and final
  transcription proceeds. Clear partial text on release/fade. No worker stdout
  parsing on the final path.
- Required gates/tests: default (partial off) G002/G003 unchanged; partial
  opt-in resource numbers recorded; partial failure leaves final transcript
  identical; no sockets/persistence in seccomp offline test; final delivery
  word-sequence tests unchanged; deterministic event coalescing tests.

## Recommendation / decision needed

Default-safe choice now is **D (final-text display)** plus the already-tested
M009 overlay protocol. For true live partials, the cleanest implementation is
**C (opt-in CPU live-text worker)** but it requires explicit approval of a P003
CPU exception and licence/model packaging policy. If P003 cannot be excepted,
run a bounded **B (NPU graph-swap rolling-window experiment)** first and stop if
PSS/P95/first-partial targets fail. Animation integration should be done after
the chosen producer is approved so the overlay protocol/lifecycle matches it.
