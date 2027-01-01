---
id: M012
status: closed
scope: Opt-in NPU option-1 partial text prototype — dedicated resident FastConformer partial worker with rolling windows and measurements
updated: 2026-12-31
---

# M012 · NPU partial text prototype

Approval reference: User message on 2026-12-31: "do the prototype and see how
it goes", following M011 exploration of NPU options 1/2.

## Scope

Build an isolated opt-in NPU live partial-text worker (option 1) that keeps
FastConformer stage0/stage1 resident, consumes streaming PCM, and emits partial
text updates for rolling windows. Measure first-partial latency, update
quality/rate, PSS/CPU/wall and concurrent final-worker contention. Do not
change default runtime behavior, animation UI, or final transcription path in
this prototype pass.

Stop condition: return with prototype measurements, feasibility verdict,
tradeoffs and a go/no-go recommendation for production integration.
