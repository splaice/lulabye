---
id: M002-sweep
date: 2026-12-30
mandate: M002
status: complete
---

# M002 · TinyASR option sweep findings

Five isolated sub-agent sweeps, one bounded pass each, existing public fixtures/source only; no production changes, downloads, training, private data or NPU runs. Raw artifacts remain under `.build/research/agent{1..5}-*/`.

## 1. Context biasing, extraction and edge cases

Artifacts: `.build/research/agent1-context/`.

- Reproduced H1 base screen (`63/2,310` errors, 2 rescues) and ran validation/fresh screens: H1/guarded TinyASR BPE graph gave `1/87` and `2/95` relative error reductions (~1–3%), far below G005's provisional `≥25%`.
- Guard is mandatory: unguarded graph changed `9/10/11` clips and worsened clips (`0/1/2`), including unrelated word changes; unrelated docs context unguarded changed `6/9/9` clips, with `0/1/1` improvements and `0/1/2` worsenings. Guarded runs had zero worsened/negation changes and zero false-context changes.
- Candidate headroom is small: reference target appears in a saved candidate for `97/96/92` clips; recoverable baseline misses only `4/0/2`; re-ranking cannot create candidates absent from beam.
- Oracle reference-source extraction rescued `8/18/8` clips when relevant, but is optimistic; upstream filters drop technical identifiers (`_`, `/`, `=`, `\`, paths, URLs, >2-digit tokens), silently drop single-token phrases, and have phrase-limit/casing/overlap quirk risks.
- Recommendation: keep LulaBye's guard for any context bias; add single-word terms and technical-identifier cleaning; do not ship unguarded shallow fusion; beam-level integration needs matched technical fixtures and separate approval.

## 2. Incremental processing and segmentation

Artifacts: `.build/research/agent2-incremental/`.

- Reusing LulaBye's existing causal `cut.blood` chunk boundaries: fixtures median duration 6.04 s; `31.5%` clips have ≥50% and `10.6%` ≥80% preprocessable before release; median short clip has 0% (mostly <8 s). `long.wav` has 17 chunks; `16/17` = `115/120 s` (`95.83%`) can be processed before release, leaving a `5.0 s` tail.
- TinyASR-style pause/0.32–3 s VAD segmentation changes nearly all boundaries (`0–2.5%` boundary agreement), adds `1–15%` decode work on fixtures and ~`55–70%` on the two-minute fixture (left-context/cap re-decode), is VAD-threshold-sensitive (27% swing), and threatens H2's identical-transcript/G003/G002 requirements.
- Recommendation: implement H2 as causal chunk pre-decode using existing boundaries, full-audio fallback, no prefix drop, unchanged voting/formatting; reject TinyASR pause/VAD/20 s segmentation, cap re-decode, left-context/pause-compression changes, live re-decode stability and word timestamps for current release-only delivery.

## 3. Decoder, confidence and failure-mode tests

Artifacts: `.build/research/agent3-decoder/`.

- Across 1,036 clips/1,492 chunks: `66.8%` clips have a multi-alternative chunk; FastConformer and Parakeet agree on `49.0%` of clips and skip Medium; runtime shortcuts need ELECTRA on `25.4%` of clips (`49.8%` of disagreeing clips). Saved WER: FastConformer 3.883%, Parakeet 5.018%, Medium 4.226%, guarded ELECTRA 4.126% (47 better/27 worse, net −21 errors), raw ELECTRA 4.083% (58 better/34 worse, net −30; 21 clips differ from guarded).
- High-margin gate (margin ≥1.0) skipped 56% of multi chunks with matching full guarded WER on this data, but is post-hoc and lacks technical/held-out validation.
- Frequency-only ranking is harmful: WER `4.226% → 5.237%`, 238 worsened clips; within-recording support is sparse (`5.19%` changed-word sites) and gave no gain.
- Added concrete failure-test recommendations: post-pause/leading silence loss, tail flush, >20 s CAP cuts, speech/no-word longevity, exit-0 empty worker / malformed packet, context overlap/Unicode/refund, duplicate punctuation, failure injection.
- Recommendation: keep existing shortcuts; add deterministic failure tests now; defer confidence gate until technical held-out validation; reject frequency-only ranking; decide empty-third-vote fail-safe policy explicitly.

## 4. Models, quantisation, packaging, multilingual and kernels

Artifacts: `.build/research/agent4-models/`.

- Runtime-66 artifacts total `560.77 MB`; G002 headroom to hard limits is tight (`10.14 MB` peak PSS, `7.89 MB` anonymous, `5.76 MB` preload). Audio/state/graph bounds already strong.
- TinyASR INT4 Zipformer is ~30–38 MiB packed but ~120 MiB RAM; CPU-first runtime conflicts with P003/P004 and G002. No training/quantisation/export scripts or checkpoints exist in the reviewed clone. `tinylid`/multilingual (~31 MB f32 RAM) is outside current English scope; SIMD/thread/low_cpu pools add idle/resident cost; Silero VAD ~1.18 MiB stack plus EOU is CPU graph work with unmeasured NPU fit.
- Packaging gap: public installer compiles graphs locally without a per-install SHA-256 manifest of compiled blobs; workers resolve model files implicitly.
- Recommendation: reject CPU runtime/default replacement, multilingual, training now, and production SIMD/thread pools; defer INT4/NPU compression and VAD/EOU to separate NPU-only evidence; small packaging manifest/doctor hardening worth exploring later.

## 5. Output formatting, paragraph model and P001 guardrails

Artifacts: `.build/research/agent5-output/`.

- Default `faithful()` preserved word keys on 4,002 unique public hypotheses (zero word insertions/deletions/substitutions), but accurate-mode `restore()` tokenizes before formatting and can drop quotes/hyphens/symbols (e.g. `foo-bar`, `$1,200`, `C++`, quotes); this is a concrete P001/G004 gap.
- Ellipsis edge cases are lost (`"I think so..."` → `"I think so."`; `"Wait... what happened?"` → `"Wait. What happened?"`). Optional prose formatter made 47 lexical changes on 4,002 hypotheses — correctly opt-in only.
- Tinypar paragraph model has no local weights, is CPU inference, emits single `\n` incompatible with `typing_text`, and `Event::Replace` rewrites committed words: conflicts with P001/current short-utterance scope. Quote balancing/end-mark/skip-digit capitalization are safe punctuation-only follow-ups after symbol/ellipsis fixes.
- Recommendation: fix accurate-mode symbol/quote preservation and ellipsis handling immediately with regression tests; selectively adopt safe punctuation rules; reject/defer tinypar/Event::Replace, word timestamps/streaming display, and default prose rewrites.
