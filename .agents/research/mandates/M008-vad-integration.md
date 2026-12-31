---
id: M008
status: closed
scope: Production integration of refined Silero VAD rejection, conservative edge trimming, and pause cuts with NPU-first resource/accuracy gates
updated: 2026-12-31
---

# M008 · VAD production integration

Approval reference: User message on 2026-12-31: "ok proceed with integration
ensure we fullfill principles and goals."

## Scope

Integrate the refined VAD policy from M007 into the production Blood runtime
and packaging: one NPU VAD pass per request for sustained speech rejection,
conservative long-edge trimming, and padded pause boundaries; preserve P001
verbatim wording, P003 NPU-first/resource budgets, P004 target hardware, P005
offline operation, P008 approved scope, and G002/G003 latency/memory gates.
Include public setup/model manifest and package staging updates, tests, and
resource evidence.

## Permitted resources and data

Pinned Silero VAD MIT model, existing public fixtures, local Intel NPU and CPU,
local build/package tools. No private audio/context, cloud inference,
training, or public redistribution of model weights in the archive.

Stop condition: stop and return for review on any P001/G004 regression, model
checksum mismatch, privacy violation, G002/G003 budget breach, or when
integration and verification evidence are complete.
