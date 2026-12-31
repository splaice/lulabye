---
id: M007
status: closed
scope: VAD refinement — reject synthetic hum false accept, screen trimming policies against WER regression, evaluate pause-cut boundaries, stop at success or diminishing returns
updated: 2026-12-31
---

# M007 · VAD refinement

Approval reference: User message on 2026-12-31: "Iterate until diminishing
returns or success removing regressions. If diminishing returns present
information to make a decision on inclusion or alternative paths to success."

## Scope

Iterate on the M006 Silero VAD NPU prototype to remove the two failed gates:
synthetic hum false acceptance and WER regression from edge trimming. Screen
sustained-speech durations and conservative trimming/segmentation policies on
the existing public fixture matrix, validate the best candidate on held-out
fixture rows, and evaluate VAD pause cuts with left-context re-decode where
feasible. Stop on success (zero false accepts, no WER regression, bounded
memory/latency) or when further variants show diminishing returns; then report
inclusion/alternative decision evidence.

## Permitted resources and data

Pinned public Silero VAD model and existing public fixtures; deterministic
synthetic noise-only probes; local Intel NPU/CPU only. No private audio,
cloud calls, model training, production runtime changes, or public package
model redistribution in this mandate. Bounded screening and validation passes.

Stop condition: stop and return for review on privacy/consent violation, model
checksum mismatch, unavailable fixture/NPU, or when success or diminishing
returns is established.
