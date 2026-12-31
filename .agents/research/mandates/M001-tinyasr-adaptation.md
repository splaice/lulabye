---
id: M001
status: approved
scope: TinyASR adaptation screen — H1 context biasing first, H2 incremental processing only after review
updated: 2026-12-30
---

# M001 · TinyASR adaptation screen

Approval reference: User message "approved" on 2026-12-30 approving the proposed
P008 mandate and H1-first order.

## Scope

Evaluate TinyASR ideas against LulaBye without replacing the NPU pipeline.

- **H1 (first):** On matched terminology fixtures, compare LulaBye with and
  without explicit decoder biasing. Measure terminology accuracy, relative
  terminology error reduction, false substitutions, critical errors, added
  median latency and added memory. Require zero word-rewriting violations and
  overhead within G005/G002/G003.
- **H2 (only after H1 review):** Prototype segmenting/caching completed audio
  during recording so less work remains at release. Require identical final
  transcripts and `P001`/`G004` checks, with improved latency inside G002
  limits.
- No model training, downloads, project-history extraction, persistent
  learning, paragraph rewriting or production integration in this mandate.

## Permitted resources and data

Public TinyASR source, documentation and benchmarks; existing LulaBye public
fixtures and replay harnesses; one small matched terminology fixture set if
needed (at most 100 utterances); local Intel NPU only. No private audio, cloud
calls or desktop typing. Isolated prototype only; no production file changes.
Record durable findings in `.agents/research/index.md`.

## Effort limits

- Stage 1: one read-only design review and candidate shortlist; no runtime
  execution.
- Stage 2 (H1): at most one isolated prototype and one evaluation pass on
  existing fixtures plus at most 100 matched terminology utterances.
- Stage 3 (H2): only after H1 review; one isolated prototype and one replay
  evaluation pass.

## Stop condition

Stop condition: stop and return for review when a candidate requires replacing the NPU
pipeline with a CPU library or persistent worker; any P001 violation or
destination-enabled rewrite appears; H1 shows no reproducible terminology gain
or introduces false substitutions, or exceeds G005/G002/G003 budgets; H2
changes any final transcript or exceeds G002/G003 limits; the effort limit is
reached; evidence undermines the expected benefit; or further work requires
model training, broader scope or production adoption.
