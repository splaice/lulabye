---
id: M010
status: closed
scope: Research implementation options for #3 live partial-text events and streaming partial; animation integration deferred
updated: 2026-12-31
---

# M010 · Live partial-text implementation research

Approval reference: User message on 2026-12-31: "research the implementation for
#3 we can work on the animation integration at the end."

## Scope

Analyze the current Blood capture/streaming pipeline, NPU graph residency and
CPU/memory budgets to choose an implementation path for live partial text.
Overlay animation integration remains deferred; existing M009 overlay protocol
work is not changed here. No new recognizer/model scope, production partial
backend, or default resource-budget changes are authorised by this research
pass.

Stop condition: return with implementation options, measured constraints, a
recommended path, and any required user decision.
