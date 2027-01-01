# Implementation plan — finish research into improvements

Status keys: [ ] pending, [~] in progress, [x] done, [D] decision/deferred.

## H2 — causal streaming pre-decode
- [x] Streaming Blood recorder (`record_stream` / `runtime/record`).
- [x] Persistent streaming acoustic warm workers (`stage_stream` / `stream_acoustic`).
- [x] Driver pumping, warm output collection, trailing-zero/worker fallback, early Medium start.
- [x] Validate with `quality/resources.py` replay on long fixture (`G002`/`G003` budgets); CPU/PSS improved, non-paced wall caveat noted.
- [x] Run paced replay subset + long fixture, verify byte-identical transcripts and latency.
- [x] Verify production staging/build path and tests.
- [x] Record H2 evaluation result and adopt/defer decision (`D002`; full matrix gate remains).

## Context biasing (guarded explicit vocabulary)
- [x] Guarded runtime candidate bias and config (`[context] terms`).
- [x] Synthetic matched terminology fixture evaluation (`M004`).
- [x] Acoustic terminology-corpus evaluation harness (`quality/context_eval.py`) + smoke test.
- [D] Beam-level NPU context fusion deferred pending matched acoustic terminology evidence (`D002`).

## Decoder / Phase 4
- [x] Evaluate confidence-gated ELECTRA on held-out saved split (`validation-fresh`); deferred pending technical/held-out validation (`D002`).
- [x] Empty-third-vote/whitespace fail-closed tests and decision.
- [x] Packaging compiled-blob manifest + unit/smoke tests.
- [x] Record decisions for deferred/rejected items (`D002`).

## Verification and closeout
- [x] Touched unit suites + `just verify` local pass.
- [x] Final closeout report with remaining release gaps and exact evidence.

## M005 — same-audio evidence matrix
- [x] Pin public technical corpus sources and prepare mixed fixture manifest.
- [x] Run bounded 0.2.0 baseline and oracle guarded-hotword evaluation.
- [x] Publish raw evidence, limitations and reproduction docs.
- [D] TinyASR comparison deferred; beyond-120 s segmentation and VAD remain deferred.

## M006 — VAD prototype
- [x] Pin Silero VAD and verify NPU compilation of the 16 kHz branch.
- [x] Evaluate non-speech rejection, VAD trimming WER and long-form segment statistics.
- [x] Record findings and limitations; no production integration until gates pass.

## M007 — VAD refinement
- [x] Remove hum false accept with sustained-speech rejection.
- [x] Screen and validate conservative long-edge trimming; no WER regression.
- [x] Evaluate padded VAD pause cuts on 110 s and 150 s fixtures; improved WER.
- [ ] Production integration and worker RSS/preload/P95 gates remain.

## M008 — VAD production integration
- [x] Blood NPU VAD worker (file/stream/edges) and driver trim/rejection integration.
- [x] Local/public packaging, model manifest, notices and setup verification.
- [x] Unit, offline-prepared, delivery, public test-install and bounded replay resource checks.
- [ ] Full 1,182-clip G002/G003 matrix refresh and production pause-cut flag remain.

## M009 — overlay text display
- [x] Add overlay partial text renderer and backwards-compatible stream protocol.
- [x] Add protocol/drawing tests and CLI demo text.
- [x] Live partial-text producer implemented via NPU partial worker (M010–M012).

## M010 — live partial text research
- [x] Map current streaming/NPU pipeline and partial-event transport gaps.
- [x] Compare NPU resident/swap, CPU partial, and final-text display options.
- [ ] Choose producer path (CPU exception vs NPU swap experiment) before animation integration.

## M011 — NPU partial-text options 1/2
- [x] Measure concurrent warm-worker PSS/wall, rolling-window stage costs and streaming chunk availability.
- [x] Record option 1 (resident/extra graph) vs option 2 (graph-swap) tradeoffs.
- [x] Decision: prototype option 1 (resident partial worker) with full capture matrix.

## M012 — NPU partial prototype
- [x] Build isolated resident FastConformer partial worker and paced harness.
- [x] Measure first-partial latency, update rate, RSS/PSS and shared-mapping overlap.
- [x] Cumulative >8 s merge and driver integration.
- [x] Animation integration via multiplexed overlay level/text pipe.
- [x] Full 1,182-clip matrix with partial off/on (corrected replay harness, performance profile): 0 transcript mismatches; all nine G002/G003 metrics pass both off and on.
- [x] Default-enable live partial text mainline (opt-out `LULABYE_PARTIAL=0`) and refresh tests/runtime/package.
