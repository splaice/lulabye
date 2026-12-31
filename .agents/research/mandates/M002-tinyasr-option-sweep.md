---
id: M002
status: closed
scope: TinyASR option sweep — all previously identified exploration items; isolated prototypes on existing public fixtures/source only
updated: 2026-12-30
---

# M002 · TinyASR option sweep

Approval reference: User message on 2026-12-30: "Swarm up to 5 sub-agents to
explore all items worth exploring. If needed have them prototype to evaluate."

## Scope

Investigate all TinyASR-derived items worth exploring for LulaBye, including
context biasing/extraction/edge cases, incremental processing and segmentation,
streaming stability and confidence/two-pass/ranking ideas, upstream failure-mode
regression scenarios, VAD/end-of-turn/word timestamps, quantised models,
training/quantisation recipes, packaging/loading/API ideas, output formatting
and paragraph behaviour, multilingual/LID scope, and benchmark/test methodology.

Prototypes must be isolated and use only existing public LulaBye fixtures,
saved candidate data, public TinyASR documentation/source, and local CPU/Python
analysis. No production file changes, production integration, deployment or
model training. No private audio/transcripts, cloud calls or desktop typing.
No model downloads in this mandate; historical upstream source/docs are enough.

## Permitted resources and data

Existing repository files and public fixtures under `.build/quality`; upstream
TinyASR source/docs already available locally; isolated write locations under
`.build/research/` or `/tmp/opencode/`. Durable findings recorded in
`.agents/research/` after lead review. Each item gets at most one bounded
analysis or prototype/evaluation pass; do not tune repeatedly on the same
fixture.

## Stop condition

Stop condition: stop and return for review when an item requires production
changes, model downloads/training, private data, external transmission,
persistent learning, or exceeds a single bounded pass/effort limit; any P001
rewriting violation or unresolved constraint breach stops that item; report
remaining unknowns and a recommended implementation order instead of adopting.
