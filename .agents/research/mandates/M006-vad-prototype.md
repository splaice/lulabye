---
id: M006
status: closed
scope: Silero VAD NPU prototype and public-fixture evaluation for trimming, silence/noise rejection, and pause cuts
updated: 2026-12-31
---

# M006 · VAD prototype and evaluation

Approval reference: User message on 2026-12-31: "ok commit and push and then
move on to #2", following the prioritized unimplemented gap list where #2 is
VAD for trimming, silence/noise rejection, and clean cuts.

## Scope

Evaluate a small public VAD model (Silero VAD, MIT, pinned upstream revision
and model SHA-256) on the local Intel NPU over existing public LulaBye fixtures
and deterministic synthetic silence/noise-only probes:

- Reject digital silence and steady noise-only clips without false accepts.
- Measure VAD speech coverage and trimming of leading/trailing silence on clean,
  noisy, conversational and technical public fixtures.
- Compare same-audio runtime transcripts before and after VAD trimming for WER
  and word-preservation regressions.
- Measure pause-based segmentation statistics and compare with the current
  `cut.blood` energy chunking on the public 110 s long fixture.
- Record reproducible raw JSON, method, limitations and recommendation.

## Permitted resources and data

Public Silero VAD source/model (MIT) and pinned public fixtures already in the
repository; local Intel NPU and CPU only; deterministic synthetic noise-only
probes. No private audio/context, cloud calls, model training, redistribution
of model weights in the public package, or production runtime changes in this
prototype mandate. One bounded evaluation pass; no tuning on the same fixture.

## Effort limits

- One extraction/compile/evaluation script and one bounded pass over the 162-row
  evidence matrix plus synthetic noise-only probes.
- One findings/evidence documentation pass.
- No production driver/worker behavior changes until review of this evidence.

Stop condition: stop and return for review on any privacy/consent issue, model checksum
mismatch, unavailable required public fixture, NPU compile/runtime failure that
blocks the prototype, or when the bounded pass and finding are complete.
