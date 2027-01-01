---
id: M011
status: closed
scope: Feasibility/tradeoff exploration of NPU-only live partial text options 1 (resident/extra graph) and 2 (graph-swap rolling window)
updated: 2026-12-31
---

# M011 · NPU partial text exploration

Approval reference: User message on 2026-12-31: "explore 1 and 2 to identify
feasibility and tradeoffs, the others are not interesting for the project."

## Scope

Measure and compare the two NPU-only partial-text approaches: resident
partial worker/extra graph (option 1) and graph-swap/rolling-window reuse of
existing FastConformer graphs (option 2). Use existing packaged workers/assets
and public fixtures only; isolated measurements and findings, no production
partial backend or animation changes. CPU-partial and final-text display are
out of scope.

Stop condition: return measured feasibility, resource/latency tradeoffs and a
recommended NPU path or stop condition.
