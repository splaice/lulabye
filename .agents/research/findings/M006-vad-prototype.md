---
id: M006-vad
date: 2026-12-31
mandate: M006
status: complete
---

# M006 · Silero VAD NPU prototype findings

## Question

Can the public Silero VAD model run on the Intel NPU and improve trimming,
silence/noise rejection and pause cuts on the public same-audio matrix without
WER regression?

## Method

Pinned Silero VAD at repository revision
`446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4` (model SHA-256
`f6f4407b…`, MIT). Extracted the 16 kHz branch, fixed input `[1,576]`
(64 context + 512 window) and state `[2,1,128]`, and compiled/ran it on the
local NPU through the local OpenVINO SDK. Evaluated the 162-row public evidence
matrix plus three deterministic synthetic noise-only probes (low/mid white
noise, 120/240 Hz hum). Threshold `0.5`, minimum run 2 frames (~64 ms), pauses
interpreted at >= 8 frames (~256 ms). Edge trimming used 0.25 s context around
the first/last active frame. For speech clips, the installed Accurate runtime
(`0.2.0`, `--raw`) transcribed the original and VAD-trimmed WAVs. No production
runtime code changed.

## Results

### Non-speech probes

- Digital silence (1 s, 3 s, 8 s): **3/3 rejected**; max probability 0.052.
- White noise low/mid (3 s synthetic): **2/2 rejected**; max probabilities
  0.079 and 0.111.
- 120/240 Hz hum (3 s synthetic): **false accept** at 0.7776 probability,
  7 active frames (~224 ms) at the start, trimmed to 0.474 s. Overall synthetic
  non-speech false-accept rate: **1/6 (16.7%)**, failing the page's zero
  false-accept gate.

### Speech retention and trimming (Accurate, `--raw`)

| Fixture | VAD rejects | Baseline WER | Trimmed WER | Word-changed clips |
| --- | ---: | ---: | ---: | ---: |
| Clean held-out, 20 | 0 | 2.36% | 1.89% | 2 |
| Noisy hiss/hum, 20 | 0 | 4.15% | 4.37% | 10 |
| Conversational MINDS-14, 15 | 0 | 8.93% | 9.52% | 2 |
| Technical, 100 | 0 | 11.64% | 12.81% | 52 |

No clip was rejected as silence; median speech-frame coverage was 81% clean,
71% noisy, 50% conversational, 74% technical. Naive threshold-0.5 edge trimming
regressed technical WER by 15 errors (52 clips changed) and slightly regressed
noisy/conversational WER; it violates the no-regression gate as implemented.

### Long-form segmentation

The 110 s concatenated fixture produced 30 VAD speech segments versus 16
current energy chunks; the 150 s fixture produced 37 segments versus 22 current
chunks. Several segments are short (~0.8–1.3 s), so left-context re-decode and
boundary WER still need evaluation; the 120 s input cap is unchanged.

## Conclusion

**Refine before production adoption.** The NPU path works and digital/white
noise plus digital silence are rejected, but two gates failed: the synthetic
hum false accept (caused by a 224 ms active burst) and WER regression from
naive edge trimming. Do not integrate this prototype into production yet.
Next bounded evaluation should use Silero's sustained-speech/min-speech duration
(>=250 ms) or a conservative long-silence-only trim, test VAD pause cuts with
left-context re-decode, and measure worker RSS/preload/P95 latency against G002
and G003. The model source is public MIT; packaging redistribution terms were
not changed in this mandate.
