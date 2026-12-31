---
id: M001-H1
date: 2026-12-30
mandate: M001
status: complete
---

# M001 H1 · Context-biasing prototype on saved Medium candidates

## Question

Can TinyASR-style shallow-fusion context biasing improve explicit terminology
without introducing false substitutions or violating LulaBye budgets?

## Method

Isolated prototype: `.agents/research/experiments/M001-context-bias.py`.
Read-only over existing public fixtures and saved Medium candidate scores; no
inference, production files, network or private data.

- Fixture set: first 100 `manifest.json` rows whose reference contains a word
  of at least 7 letters; the longest such word is the explicit target term
  (oracle vocabulary from the reference). `2,310` reference words.
- Bias: explicit phrase vocabulary; `1.3` bonus per matched word, matching
  TinyASR's default per-BPE-token score as a word-level approximation.
- Selection: existing guarded LulaBye candidate scoring, allowing a candidate
  substitution only when it introduces a listed context word; otherwise retain
  the existing frequency guard.
- Control: a deterministic distractor term from the next fixture supplied to
  each clip.

## Results

| Condition | Errors / words | WER | Changed clips | Improved | Worsened | Negation changes |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 63 / 2,310 | 2.727% | — | — | — | — |
| Context-biased | 61 / 2,310 | 2.641% | 2 | 2 | 0 | 0 |
| Distractor control | 63 / 2,310 | 2.727% | 0 | 0 | 0 | 0 |

- Target term present: `93 → 95` of 100 (both changes were correct target-term rescues).
- Relative error reduction: `2/63 = 3.17%` (below G005 target `≥25%`).
- Local Python selection overhead: median `0.027 → 0.038 ms/clip`; max `0.186 ms`.
- Improved examples: `2961-960-0021` (`opposition → apposition`) and
  `61-70968-0039` (`stutley → stuteley`).

## Limitations and conclusion

This is a proxy for mechanism safety, not agent-directed or technical speech:
fixtures are public audiobook readings, vocabulary is oracle-derived, and the
prototype operates only on saved Medium alternatives rather than inside the
NPU beam search. It cannot rescue terms absent from the candidate list; 98 of
100 clips were unchanged. End-to-end NPU latency, memory and production
terminology accuracy remain unmeasured. No `P001` word rewriting occurred.

**Recommendation: refine, not adopt.** The mechanism showed zero harm on this
100-clip screen (including the distractor control), but the gain is small and
candidate-limited. A follow-up would need matched agent-directed terminology
fixtures and beam-level context biasing; that requires separate approval.
H2 (incremental processing) was not started; H1 reached its effort limit.
