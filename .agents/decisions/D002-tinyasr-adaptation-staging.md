---
id: D002
title: TinyASR-derived improvements — staged adoption and deferrals
date: 2026-12-30
status: accepted
principles: [P001, P002, P003, P004, P005, P006, P007, P008]
goals: [G001, G002, G003, G004, G005, G006, G007]
---

## Decision

Adopt the safe, evidence-backed parts of the TinyASR option sweep; defer
higher-risk changes pending the stated evidence:

**Adopted / implemented**
- Preserve lexical/decorative surface through Python restoration/formatting;
  preserve ellipses, abbreviations, camelCase identifiers, duplicate-mark
  collapse and fail-closed empty/whitespace worker handling.
- Guarded explicit context vocabulary (`[context] terms`, bounded, inspectable,
  bias-only) in candidate selection; keep the word-count/frequency/negation
  guard and reject unguarded substitutions.
- H2 causal chunk pre-decode using existing `cut.blood` boundaries: streaming
  Blood recorder, persistent streaming warm acoustic workers, driver pumping,
  early Medium start, and full-pipeline fallback on trailing zeros/worker
  failure. Per-clip output digests matched release-66 in paced replay.
- Compiled-model SHA-256 manifest generation and install verification.

**Deferred / rejected for now**
- Beam-level NPU context fusion: no matched acoustic agent-directed terminology
  corpus; current evidence is proxy/synthetic only.
- Confidence-gated ELECTRA: threshold `1.0` improved one held-out public split
  slightly (`122 -> 121` errors, `1` changed clip, `70` chunks skipped) but is
  post-hoc audiobook evidence without technical-term validation.
- TinyASR CPU runtime replacement, multilingual/tinylid, tinypar/Event::Replace,
  VAD/EOU/pause re-segmentation for H2, unguarded shallow fusion, frequency-only
  ranking and within-recording ranking tie-breaks.

## Evidence

- [M001 H1 context prototype](../research/findings/M001-h1-context-biasing.md)
- [M002 option sweep](../research/findings/M002-tinyasr-option-sweep.md)
- [M003 phases 1-4](../research/findings/M003-phase-execution.md)

Paced replay on `long.wav` Accurate (`--speed 10` simulation) reduced
release-to-output from `1,246–1,307 ms` to `922–1,011 ms` across runs with
byte-identical transcripts; five validation clips reduced `357 -> 274 ms`.
Paced CPU increased in the Python harness; full paced-matrix / production
`G002` budget confirmation remains a release gate.

## Conditions for reconsideration

Revisit beam-level context fusion and confidence gating after an approved
matched agent-directed terminology corpus is available and full-recorded-run
resource confirmation shows `G002`/`G003` compliance. Revisit H2 default
adoption after full paced replay and warm-worker resource evidence; keep
fallback path if any identity or budget gate fails.
