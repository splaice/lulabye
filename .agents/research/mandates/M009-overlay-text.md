---
id: M009
status: closed
scope: Overlay text feasibility — render partial text in animation and extend level stream protocol; no new partial ASR backend yet
updated: 2026-12-31
---

# M009 · Overlay text display prototype

Approval reference: User message on 2026-12-31: "for #3 we should see if we can
partial the text in the animation."

## Scope

Prototype text rendering and a backwards-compatible control protocol in the
existing `lulabye-dust` overlay so partial text can be shown in the animation.
Evaluate whether a live partial-text producer is feasible with existing NPU
workers without violating P003/P004 memory/latency constraints; report source
options and limitations. No new recognizer backend or production partial ASR
integration in this prototype mandate.

Stop condition: stop and return for review when overlay rendering/protocol is
verified or when source feasibility requires a resource/scope decision.
