---
id: M007-vad-refine
date: 2026-12-31
mandate: M007
status: complete
---

# M007 · VAD refinement findings

## Question

Can the M006 VAD regressions be removed by requiring sustained speech for
rejection and using conservative edge trimming, and can VAD pause cuts beat
the current energy cuts on the long fixtures?

## Method

Used the same pinned Silero VAD NPU prototype (`quality/vad.py`) and added
`quality/vad_refine.py` with reproducible raw output in
`quality/evidence/vad-refined-results.json`.

- Rejection: probability >=0.5 sustained for **8 frames (~256 ms)**.
- Edge trimming: only trim leading/trailing silence **>=1.0 s**; keep 0.5 s
  context. Screen variants on a deterministic 20-clip technical subset, then
  validate on the remaining 80 technical clips plus all clean/noisy/
  conversational clips (135-row validation set), then one full 155-speech-clip
  run of the selected policy.
- Long cuts: active runs at >=0.5, merge pauses <256 ms, pad **0.1 s**, decode
  each segment with the installed Accurate runtime and join; compare with
  current energy chunks on the 110 s and 150 s concatenated public fixtures.

## Screening and validation

- Minimum run length 8/10/12/16 frames all gave **0 false accepts and 0 speech
  rejects** across the non-speech probes and all 155 speech clips. M006's hum
  burst was 7 frames (~224 ms), so the standard ~256 ms gate removes it.
- Screen (20 technical clips): naive pad 0.25 s / 0.5 s regressed WER
  (14.57% -> 16.54% / 16.93%). Conservative candidates `pad1.0_t0.5` and
  `longedge1s_pad0.5_t0.5` were non-regressive; validation on 135 held-out
  clips confirmed no category regression (`7.514% -> 7.418%`).
- Further variants showed diminishing returns: more conservative
  `longedge1.5s_pad0.5_t0.1` changed 0/135 clips (same WER), while aggressive
  low-threshold edge trim regressed technical WER on validation. Selected
  policy: threshold 0.5, trim only edges >=1.0 s, keep 0.5 s context.

## Full selected-policy results

### Non-speech

| Probe | Result |
|---|---:|
| Digital silence 1/3/8 s | 3/3 rejected |
| Synthetic white noise low/mid | 2/2 rejected |
| Synthetic 120/240 Hz hum | rejected (no sustained 256 ms run) |
| **Total** | **0/6 false accepts** |

### Speech trimming (155 clips, 2,330 reference words)

| Fixture | Baseline WER | Refined WER | Clips trimmed | Word-changed clips |
|---|---:|---:|---:|---:|
| Clean, 20 | 2.358% | 2.358% | 0 | 0 |
| Noisy, 20 | 4.148% | 4.148% | 0 | 0 |
| Conversational, 15 | 8.929% | 7.738% | 11 | 1 |
| Technical, 100 | 11.641% | 11.641% | 18 | 7 |
| **All speech** | **8.283%** | **8.197%** | — | **8** |

No speech clip was rejected. Clean/noisy WER is unchanged, conversational
improved by 2 errors, and technical aggregate WER is unchanged; 7 technical
clips changed words with compensating errors, so production should retain
transcript-diff tests for that residual sensitivity.

### Pause-cut long-form results

| Fixture | Energy chunks WER | VAD padded 0.1 s WER | VAD unpadded WER |
|---|---:|---:|---:|
| long-110s (16 / 30 chunks) | 2.933% (10 err) | **2.346% (8 err)** | 4.399% (15 err) |
| long-150s (22 / 37 chunks) | 2.826% (13 err) | **2.391% (11 err)** | 3.913% (18 err) |

Padded VAD cuts beat energy chunks on both fixtures and make the 150 s fixture
processable by chunking; unpadded cuts are worse, so 0.1 s padding is
essential. Determinism on repeated NPU run: max probability difference
**0.0**. NPU vs CPU on one clean clip differed by up to 0.428 probability; this
is a prototype parity caveat for any future CPU fallback, not for NPU-only
execution.

## Conclusion

**Success removing the prototype regressions.** The refined VAD policy has
zero non-speech false accepts, no WER regression on normal speech, and padded
VAD pause cuts improve both long fixtures. Diminishing returns appeared in
further trim aggressiveness. Recommended inclusion path: production-integrate
the sustained rejection + conservative long-edge trim + padded pause cuts with
one NPU VAD pass per request, then measure worker PSS/preload/P95 and packaging
model/license terms before release. Alternative if full integration is too
costly: adopt rejection and conservative trim only, and keep VAD cuts behind a
separate flag until RSS/P95 gates confirm them.
