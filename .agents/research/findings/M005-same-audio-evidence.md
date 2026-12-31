---
id: M005-evidence
date: 2026-12-31
mandate: M005
status: complete
---

# M005 · Same-audio evidence matrix findings

## Question

Can the 0.2.0 runtime be measured on one public same-audio matrix covering
technical terminology, names/terms, clean speech, noise, conversational speech,
silence, boundary durations and long holds, with reproducible evidence and a
guarded explicit-hotword check — without a TinyASR comparison?

## Method

Implemented `quality/evidence.py`, committed fixture manifest and source pins
(`quality/evidence/manifest.json`, `quality/technical_sources.json`), and ran
one bounded pass against the installed system runtime `lulabye 0.2.0-1`
(commit `f58a85a`, binary SHA-256 `95d1d3b3…`). The run used `--raw` file CLI,
pinned public audio, 162 rows / 1,411 words in the speech categories, and the
per-clip reference `target_terms` as an oracle `[context] terms` list for the
technical hotword check. Audio was regenerated under `.build/quality/evidence/`
and not committed.

## Results

| Fixture | Accurate WER | Fast WER | Accurate median / P95 ms | Peak PSS MB |
| --- | ---: | ---: | ---: | ---: |
| Clean held-out, 20 clips / 424 words | 2.36% | 3.77% | 214.6 / 323.1 | 142.8 |
| Noisy hiss/hum, 20 clips / 458 words | 4.15% | 5.24% | 239.2 / 333.8 | 143.5 |
| Conversational MINDS-14, 15 clips / 168 words | 8.93% | 9.52% | 204.5 / 248.2 | 140.1 |
| Technical, 100 clips / 1,280 words | 11.64% | 15.08% | 238.1 / 303.9 | 140.1 |
| Long 110 s / 341 words | 2.93% | — | 1,058.4 | 174.6 |

- Technical target-term accuracy: **61/101 (60.4%)** Accurate, **58/101
  (57.4%)** Fast.
- Oracle explicit context on the technical set: **61/101** terms, **149 → 150**
  errors, WER **11.64% → 11.72%**, one changed clip (`speaker` → `speeder`).
  It did not meet G005's ≥25% relative terminology-error reduction and changed
  an unrelated word instead of rescuing a target term.
- Silence: 1 s / 3 s / 8 s digital silence all rejected (exit 1, no output).
- Boundary: highest-energy 0.25 s public speech fragment accepted; 0.24 s
  rejected. This matches the documented 0.25–120 s range.
- Long-form: 110 s accepted at 2.93% WER; 150 s rejected, exposing the current
  120 s cap and the unimplemented beyond-120 s segmentation gap.

## Limitations

The technical corpus is one speaker, quiet indoor, read technical sentences
from a public CC-BY-4.0 dataset. Oracle hotwords are an upper-bound mechanism
check, not a realistic vocabulary extraction test. Latency is cold file CLI
wall time, not desktop release-to-output or typing. The 0.2.0 run was against
the installed package while the evidence harness/docs were uncommitted in the
working tree; the runtime binary and model manifest digests are recorded in
the result JSON. No TinyASR comparison was run per the approved scope.

## Conclusion

**Evidence published; refine context/guard and long-form scope.** The matrix
is now reproducible and records baseline accuracy, latency, memory and failure
behavior. The current explicit hotword path does not show a gain on matched
technical speech and produced one unrelated substitution; investigate candidate
availability and the guard before further G005 claims. VAD, beyond-120 s
segmentation, and TinyASR comparison remain separate deferred decisions.

## Follow-up fix (2026-12-31)

The unrelated `speaker` → `speeder` change was traced to the guarded context
selector using Medium's raw argmax (`speak`) as its guard baseline. With any
non-empty `[context] terms` list, `select_chunks` rejected the normal ELECTRA
repair to `speaker`; FastConformer's `speeder` then won the three-way tie. It
reproduced with an unrelated `terms = ["GitHub"]` config and did not occur
with `terms = []`.

Fixed in the working tree in `quality/electra_runtime.py` and
`runtime/blood/electra.blood`: the guard now compares against the normal
(default) selected candidate, preserving ordinary ELECTRA repairs while still
allowing guarded hotword overrides. `context_allowed` now uses the same
normalized word tokenizer as `context_bonus`, including hyphenated phrases and
normalized negation forms. Python and Blood regression tests cover the clip
packet and unrelated-term control.

A rerun on a rebuilt driver over the same 100 technical clips produced
`changed_clips: 0`, `word_preserved_false: 0`, WER 11.64% (149 errors) and
61/101 terms, identical to the baseline. The published 0.2.0 artifacts and
`results-0.2.0.json` remain the pre-fix package record; rebuild/re-release
before refreshing the public evidence file. Oracle hotwords still produced no
term rescues on this technical set, which remains a separate G005 gap.
