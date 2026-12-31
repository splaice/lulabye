---
id: M008-vad-integration
date: 2026-12-31
mandate: M008
status: complete
---

# M008 · VAD production integration findings

## Implemented

- **NPU VAD worker**: `runtime/vad_worker.blood` + `npu/level_zero.blood`
  directly bind the four Silero tensors (input `[1,576]`, state `[2,1,128]`,
  output `[1,1]`, stateN `[2,1,128]`) through the existing Level Zero graph
  extension. No OpenVINO runtime is added to the installed package.
- **Modes**: file/edges modes read WAV and print conservative trim `start end`
  sample bounds; stream mode consumes raw f32 PCM from stdin so capture can
  overlap VAD with recording. Long recordings (>20 s) scan 8 s edges first and
  fall back to a full scan if either edge lacks sustained speech. Graph import
  uses the existing driver gate lock.
- **Driver**: file requests run VAD before ASR and reject when no sustained
  speech (~256 ms at p>=0.5) exists. Capture preloads a streaming VAD worker,
  feeds it during recording, overlaps speculative full-audio ASR at release,
  discards output when VAD rejects, and reruns fresh with VAD bounds only when
  conservative long-edge trimming changed the bounds. Trim bounds are passed
  to fresh workers through `LULABYE_VAD_TRIM` and to preloaded deferred warm
  workers through a mode-3 plan over stdin. Fast-pipe launcher bypass was
  removed so all file modes pass through the driver/VAD gate.
- **Packaging**: local package stages `vad/worker` and `vad/model.blob` and
  symlinks the blob under `/usr/share/lulabye`; public setup downloads the
  pinned MIT Silero ONNX revision, extracts the 16 kHz branch, compiles it on
  the NPU with OpenVINO, and includes it in `models.sha256` (7 blobs). Public
  archives remain model-free. Silero MIT attribution/license added to notices
  and setup adds `onnx==1.24.0` for graph extraction.

## Verification

- `quality/evidence.py` run against the integrated runtime: clean 20 clips
  WER unchanged 2.358%; noisy unchanged 4.148%; conversational Accurate
  improved 8.929% -> 7.738% (15 -> 13 errors), Fast improved 9.524% -> 7.738%;
  technical Accurate unchanged 11.641% (149 errors); technical Fast moved
  15.078% -> 15.234% (193 -> 195 errors, terms 58/101 -> 56/101); Fast overall
  across all speech improved by one error (249 -> 248). Silence 3/3 rejected;
  boundary 0.25 s accepted / 0.24 s rejected.
- Capture replay (`quality/resources.py --replay`, validation first 20 and
  long x3, integrated runtime vs installed 0.2.0 on this host): release-to-
  output short ~400–431 ms vs 338–362 ms (about +40–70 ms); long 110 s
  1236–1256 ms vs 1176–1186 ms (about +60–70 ms, within the 1500 ms limit).
  Peak PSS 135 MB short / 181 MB long (limits 150/200). CPU deltas were
  +16–40 ms in the same replay; full 1,182-clip matrix was not rerun in this
  bounded pass, so release-evidence JSON still holds pre-VAD numbers.
- `just test` 68 passed; `just verify` 4/4 Local PASS; public archive/package
  rebuilt and isolated `setup-user` + `test-install` passed with 7 model blobs
  and fast/accurate speech tests.

## Principles / goals / limitations

- P001 preserved by word-sequence tests and unchanged formatted output paths;
  P003/P004 NPU-only direct Level Zero VAD, no CPU fallback, memory within
  short/long limits; P005 setup/speech works offline after preparation; P008
  bounded M008 scope.
- Residual: technical Fast WER +2 errors / -2 target terms on this single-
  speaker corpus; full G002/G003 matrix and release evidence refresh remain
  required before a new release. Pause-based VAD cuts remain the documented
  alternative path (not yet wired into worker cut loops); current integration
  ships the safer rejection + conservative edge trim subset.

## Conclusion

Rejection and conservative trimming are integrated and verified end to end in
the production Blood runtime with NPU-only execution and passing local gates.
Refresh the full resource matrix and decide whether to wire padded pause cuts
behind a flag in the next release cycle; monitor technical Fast sensitivity.
