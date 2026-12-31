---
id: M003-phases
date: 2026-12-30
mandate: M003
status: complete
---

# M003 · Phases 1-4 execution findings

## Phase 1 — correctness and guardrails (implemented)

- Rewrote `runtime/prose.py` tokenization to preserve non-word decorations,
  quotes, hyphens, symbols, Unicode and raw spacing (`lead`, `before_mark`,
  `mark`, `after_mark`, `space_before`), and to retain those decorations through
  voting/restoration and formatting. `quality/voting.py` word extraction now
  handles Unicode word tokens.
- `faithful()` now preserves ellipses and abbreviations, rejects whitespace-only
  output, and normalizes duplicate punctuation without changing words. The
  fast-pipe and full driver reject whitespace-only worker output.
- Hardened `quality/neural.py` `acceptable()` against differing word counts,
  Unicode, and authorized context phrases via case-insensitive phrase
  allowlisting and difflib span checks; production default behavior unchanged.
- Added regression tests in `quality/test_verbatim.py`,
  `quality/test_invariants.py`, `quality/test_resources.py` covering accurate
  symbols/quotes/raw fidelity, ellipses/abbreviations, duplicate punctuation,
  long transcripts, whitespace/empty workers, malformed packets and guard edge
  cases. Local unit suites pass (`44` tests across touched suites) and
  `just verify` passes locally; release gaps unchanged.

## Phase 2 — H2 causal pre-decode prototype (isolated)

Artifacts: `.agents/research/experiments/M003-h2-causal-predecode.py`,
`.build/research/h2/result.json`.

- Exact `cut.blood` boundary reproduction and paced availability simulation on
  `.build/quality/long.wav` (`120 s`, `17` chunks) with release-66 Accurate:
  `16/17` chunks (`94.1%`) dispatchable before release; simulated remaining
  release work `0.545 s` using cold per-chunk command timings (warm-worker
  production time expected lower).
- Full-file and concatenated chunk outputs were **byte-identical** (same SHA-256
  digest, `168` words), validating transcript identity by construction.
- Production capture protocol integration remains gated on a real paced replay
  evaluation with warm workers, cancellation/fallback tests and G002/G003
  budget confirmation; no production capture protocol was changed.

## Phase 3 — guarded context fixture (isolated)

Artifacts: `.agents/research/experiments/M004-context-guard.py`,
`.build/research/phase3/context-guard-result.json`.

- `14` matched synthetic agent-directed terminology fixtures (GitHub, OpenAI,
  NPU, lulabye, user_name, /srv/app, 8080, FastConformer, OpenVINO,
  C++, café, and negation/control cases).
- Baseline `3/14`; guarded matched context `14/14`; guarded distractor `3/14`
  (unchanged); guarded false substitutions `0`; negation changes `0`; mean
  selection overhead `0.03 ms`. These are transcript-level synthetic fixtures,
  not acoustic/technical speech evidence.
- Guard hardening is implemented; live NPU beam-level context fusion remains
  deferred until matched acoustic terminology fixtures and separate gated
  approval.

## Phase 4 — conditional follow-ups

- **Empty third-vote / whitespace-output policy:** fail-closed confirmed and
  covered by tests. No silent fallback added.
- **Compiled-blob manifest hardening:** `packaging/github/models.py` now writes
  `models.sha256` for every compiled/relevant model asset and
  `packaging/github/install.sh` verifies it before speech tests.
- **Confidence-gated ELECTRA / beam-level fusion:** deferred; saved-fixture
  evidence was post-hoc and lacks matched technical/held-out validation.
- **Frequency-only / within-recording ranking:** rejected (harmful/sparse).
- **TinyASR CPU runtime, multilingual/tinylid, tinypar/Event::Replace, unguarded
  fusion, VAD/EOU pause segmentation for H2:** rejected or deferred as documented
  in M002 findings.

## Verification

`PYTHONPATH=runtime:quality python3 -B -m unittest test_verbatim test_invariants
test_prose test_conversation test_phase63 test_resources test_neural` → 44
tests OK. `just verify` → local PASS, release BLOCKED by existing gaps.
`packaging/github/models.py` compiles and `packaging/github/install.sh` passes
`bash -n`.

## Follow-up start (2026-12-30)

- Extracted model manifest writing/verification into
  `packaging/github/model_manifest.py` (included in the GitHub bundle via
  `packaging/github/build.sh`). Smoke test against the release-66 asset set
  wrote/verified `11` assets and detected a tampered file.
- Added `quality/paced_replay.py`, a resources.py variant whose stub recorder
  writes PCM progressively to the capture memfd at real-time pace, timestamps
  release and measures release-to-output latency. Smoke-tested on one public
  validation fixture in Fast mode (`--speed 8` simulation); both runs produced
  matching digests. This harness is ready for the H2 production-protocol
  evaluation gate.
- Implemented opt-in explicit context vocabulary support in the runtime:
  `[context] terms = [...]` in `vocabulary.toml` (bounded to 32 printable
  terms) feeds guarded candidate-selection bias in `electra_runtime.py`;
  `prose.choose_medium` passes terms only when configured, and default
  behavior is unchanged. Guard rejects unauthorized substitutions and
  negation deletion; unit tests cover selection, distractors and negation.
- Preserved camelCase identifiers during sentence capitalization
  (`iPhone is ready` -> `iPhone is ready.`), with regression test.
- Documented `[context] terms` in `runtime/README.md`, added end-to-end
  `choose_medium` phrase-passing coverage, and added a manifest write/verify/
  tamper unit test. Local suites now pass `50` tests.
- Implemented the production streaming recorder prerequisite for H2:
  `native/desktop.blood` now has `record_stream`, flushing captured f32 PCM to a
  sink fd every ~20 ms while recording; `runtime/record.blood` uses it to stream
  progressively to the driver memfd instead of buffering until stop. Rebuilt
  `npu/build.sh desktop` and `runtime/record.sh`; fake-`pw-record` integration
  test observed memfd growth during recording (`6,444 -> 64,044` bytes), `R`
  at release, and clean exit (`17,600` samples).
- Implemented persistent streaming warm workers and driver pumping:
  `quality/acoustic.blood` adds `stage_stream`/`stream_acoustic` (stage0
  processes chunks while recording, stage1 runs once at EOF); `runtime/warm.blood`
  accepts `stream`; `runtime/lulabye_launcher.py` pumps growing memfd PCM to warm
  workers, handles trailing-zero/failed-worker fallback to the full pipeline,
  and starts Medium early at release. Rebuilt desktop/acoustic/warm binaries.
- Paced replay on `long.wav` Accurate (`--speed 10` simulation):
  release-to-output `1,307 -> 1,011 ms` (one run; earlier run `1,246 -> 922 ms`)
  with byte-identical transcript digests; five validation clips `357 -> 274 ms`.
  Non-paced `quality/resources.py` long replay: CPU `931 -> 904 ms`, peak PSS
  `177 -> 163 MB`, anonymous PSS `50 -> 37 MB`, but wall rose under the
  all-at-once stub recorder (`1267 -> 1398 ms`) because it no longer models
  streaming. Paced CPU rose (`~0.97 -> 1.17 s` in the Python-paced harness);
  full paced-matrix and production `G002` budget confirmation remain the gate.
- Added `quality/context_eval.py` for approved acoustic terminology corpora;
  smoke test on a public clip with `terms=["Marie"]` produced identical
  transcript, `0` word changes and `0` errors. Held-out confidence-gate check
  (`validation-fresh`, threshold `1.0`) gave `122 -> 121` errors, `1` changed
  clip, `70` skipped chunks; deferred in D002 because evidence is post-hoc
  audiobook-only.
