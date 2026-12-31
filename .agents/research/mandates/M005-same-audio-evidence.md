---
id: M005
status: closed
scope: Matched terminology/long-form fixture matrix, 0.2.0 baseline, guarded hotword evaluation, and public same-audio evidence
updated: 2026-12-31
---

# M005 · Same-audio evaluation and public evidence

Approval reference: User messages on 2026-12-31: "1. approve M005 2. B can do C
later if needed. 3. No 4. Agree with proposal" approving the proposed M005
scope, public-corpus fixture expansion, no TinyASR comparison, and repository
plus Canvi publication.

## Scope

Build and run the matched terminology/long-form fixture matrix and same-audio
evaluation harness for LulaBye 0.2.0:

- Prepare a public technical/terminology fixture set from the pinned
  [`danielrosehill/ASR-Technical-Sentences`](https://huggingface.co/datasets/danielrosehill/ASR-Technical-Sentences)
  CC-BY-4.0 dataset (single-speaker limitation recorded explicitly).
- Reuse existing public clean, noisy (hiss/hum), conversational (MINDS-14),
  and long-form fixtures; add deterministic digital-silence, 0.25 s boundary,
  and beyond-120 s concatenated public fixtures.
- Run one bounded baseline pass against the installed 0.2.0 Accurate and Fast
  runtimes, including a guarded explicit hotword comparison on the matched
  technical clips using each clip's reference `target_terms` as an oracle
  hotword list (limitation recorded explicitly).
- Publish aggregate and per-clip evidence, fixture manifests, checksums and
  limitations under `quality/`; update `quality/README.md` and the Canvi
  TinyASR plan.

## Permitted resources and data

Public repository fixtures and the pinned public dataset above; local Intel
NPU machine only. No TinyASR build/comparison in this mandate. No private
audio, clipboard, window titles, transcripts or user-specific context; no
cloud calls, model training or redistribution of third-party audio. One
bounded evaluation pass per fixture set; no tuning on the same fixture.

## Effort limits

- One fixture-preparation pass.
- One baseline/hotword evaluation pass.
- One documentation/publication pass.
- No production runtime behavior changes; harness and evidence only.

## Stop condition

Stop and return for review on any P001/G004 word-rewriting violation, privacy
or consent violation, unavailable required public fixture, model checksum
mismatch, or G002/G003 resource/latency budget breach; or when the bounded
passes above are complete.
