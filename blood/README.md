# Blood implementation

## Standalone worker

The [0.1.0-10 Arch package](../README.md) runs the direct [Level Zero worker](../npu/README.md) on the Intel NPU. Build it locally with `just blood-desktop`. The desktop code lives in `native/` and `npu/`, with shared kernels in `blood/`. Only amplitude bytes reach the optional Blood renderer in `overlay/`. The separate `just blood-native` OpenVINO worker provides a development reference and prepares checkout graphs.

- File mode accepts mono 16 kHz audio from 0.25 to 120 seconds. Blood reads integer PCM WAV directly and falls back to libsndfile for other supported inputs, including float WAV, AIFF, FLAC and Ogg.
- The pinned Blood TOML parser reads TOML 1.0. Configuration and formatted output each have a 1 MiB limit. Use `--raw` to bypass configuration.
- Hold uses the Omarchy marker. Toggle starts or finishes recording. Direct start runs in the foreground until stop or the deadline. Capture uses anonymous memory. Recording sends text to wl-copy or to wtype with `--type`. File mode prints unless given `--type`.

### Desktop verification

Run `just test-blood-desktop` with the prepared checkout NPU cache, C++ reference and public fixtures. Use `just blood-release-timing` for six alternating pairs per clip after warmup. The timer starts when the test removes the hold marker. It ends when a raw terminal in private Sway reads the last typed byte. This includes capture shutdown, inference, formatting and wtype delivery. The recorder supplies public audio and the overlay is disabled. Live microphone buffering and the user’s compositor can change actual latency.

### Standalone verification

After running `just blood-prepare NPU`, build the C++ reference and run these checks from the project root.

```sh
just build
just test-blood-native
just test-blood-wav
just test-blood-prepare NPU
just blood-native-parity CTC
just blood-native-corpus CTC
just blood-fixtures
just blood-accept CTC
just blood-compat CTC
just test-blood-wayland
just test-blood-operators
```

For timing run `just blood-native-timing`. With the Blood release installed and the original archive available, `just blood-installed-timing` compares packaged versions. The Wayland test uses private headless Sway, Foot, synthetic recorder input and real typing and clipboard tools. Speech comparisons measure agreement with C++ on public and generated fixtures. They do not establish transcription accuracy.

## Build and verify the hybrid

The earlier hybrid file transcriber combines a C++ host with exported Blood kernels. It remains available for differential testing.

Run from the project root. Use Linux x86-64 with Clang 16+ and the normal LulaBye development prerequisites. The pinned compiler is [Blood v0.0.19](https://github.com/anomalyco/blood/releases/tag/v0.0.19). It is pre-alpha. The SDK recipe verifies the Linux archive digest before extracting into .build/blood-sdk. An exact version already on PATH also works. The release test mode avoids a development-mode TLS linker mismatch seen with Clang 23 on this machine.

```sh
just blood-sdk
just blood-unit
just deps
just test-blood
just build
just ctc
just blood-parity CTC
just blood-file sample.wav --raw
```

Skip preparation when blobs are already present. The NPU needs the normal driver and device access. The hybrid file worker defaults to NPU. It rejects desktop commands and `--type`. File transcription prints to the terminal. Use only public fixtures in test logs.

- `just blood-unit` runs the kernel contracts without model data or the OpenVINO SDK.
- `just blood` tests and builds a static library plus the generated ABI header and links ./lulabye-blood. Rebuild after changes. `just test-blood` also checks the C++ comparison harness and negative CLI cases (Python 3).
- `just blood-parity DEVICE` needs ./lulabye built separately. It checks the speech feature tensor before comparing exact raw and formatted transcripts on the ALSA sequence and on 120 seconds of repeated speech. It checks custom replacements, invalid entries and raw bypass using temporary configuration files. It enforces the NPU memory cap on the long input. CPU compatibility runs may exceed the cap.
- `just clean` removes the local compiler and generated build intermediates. Reinstall the compiler with the first command. Blood maintains a separate ignored store in blood/.blood.

## DS4 practice

Run `pi-wave auth status` and confirm Tinybox is ready and worker-guard is installed. Use `just blood-wave collapse`, then `just blood-wave cut`, `just blood-wave window`, `just blood-wave assemble` and `just blood-wave cleanup`. For audio processing, run `just blood-wave normalize`, `just blood-wave filterbank` and `just blood-wave mel`. For SIMD use `just blood-wave window8` and `just blood-wave mel8`. These are independent exercises. Each copies SPEC.md and Blood sources to a fresh Git snapshot under .blood-trials, replaces only the selected kernel with a stub and requests one local DeepSeek V4.1 Flash worker. Keep the scratch directory outside .pi-waves because pi-wave treats that name as internal state. The original checkout needs no Git initialization. After reviewing the generated source, run `just blood-trial PATH` with the worktree printed by the runner. It compiles a separate library, runs the project’s native differential tests, and benchmarks the candidate without replacing either worker.

The worker sees the other reviewed examples, the signatures, explicit numeric bounds and immutable tests. The compiler must be on the inherited absolute PATH because ignored SDK files are absent from worktrees. The custom language preset needs an explicit gate. The runner shows the diff and reruns release tests, check and lint. Inspect the printed worktree and its results before copying any candidate. No automatic landing. Trials retain local artifacts and generated stores, which can exceed 100 MB each.

### What worked

The first implementation passes took 5 turns for collapse, 6 for cut and 5 for window. Each passed its scoped gate with zero retries. This measures three small tasks on one configuration. It does not establish model training or consistent success on larger ports. The durable learning is in the examples, executable tests and [shared contract](../SPEC.md).

### Phase 5 findings

DS4 implemented assembly in eight turns, recovering from one tool error. Its first passing solution scanned all selected pieces twice. Review combined the length check and copy in one pass. Check each piece against remaining capacity before copying. Validate UTF-8 after joining because a code point can span tokens. The compiler accepts `std.bytes.validate_utf8(data) catch { std.Malformed { .. } => { return false } }` in a boolean helper.

The adapter packs vocabulary bytes and offsets once per chunk. It drops the scratch buffer on error. Malformed joined UTF-8 now fails explicitly in the Blood path. C++ passes those bytes through. Valid transcripts must still match exactly. Test malformed input separately from valid differential cases.

### Phase 6 findings

DS4 produced the formatter in five turns with no tool errors. Review consolidated the ASCII matching helpers and the question and greeting lists. The independent C++ suite runs 2,016 comparisons on fixed and seeded inputs across all capitalization and punctuation settings. It exercises equal or overlapping rules, multibyte boundaries, multiple sentences, spoken punctuation and output buffer expansion.

For Blood 0.0.19 call an exported function directly from a test. A normal helper calling the export triggers a service wiring error. The tests in cleanup_tests.blood pass the returned count and output bytes to the assertion helper instead. Keep the offset validation and capacity checks in the kernel. The caller retries only the insufficient-capacity result.

The host loads TOML and appends the spoken punctuation rules after user rules. Blood selects the longest match and preserves the first match on ties. Raw mode skips both configuration loading and formatting. The timing recipe uses raw mode, so use the parity recipe to exercise formatting.

### Phase 7 findings

DS4 implemented normalization and filter construction in eight turns each and the frame calculation in six. Review restored the reference multiplication and division order when constructing edges. Walking the increasing lower bin boundary avoids scanning every frequency twice per band. Validate bin indices while accumulating power. If validation fails, discard the partial tensor.

Blood 0.0.19 implements `std.f32.ln` by rounding a double-precision result. It passed the original unit tests but differed from system `logf` by up to 2.38e-7 on the seeded spectra. The Blood mel function calls `Libm.logf` through the existing system math library. The native precision regression test uses power 0.271484375, unit weight and width 2. Keep the operation order and the 2^-24 floor intact.

An initial DS4 replay hit the 18-turn limit when a constant expression in the Blood test disagreed with the runtime logarithm. Keep this probe in parity.cpp with a volatile input to force a runtime comparison. The next replay finished in five turns and its generated library passed the C++ comparison harness. Checking the generated library independently matters because the initial unit tests alone missed the numerical difference.

The comparison harness checks exact edges, offsets, bins, weights, raw log energies and normalization at 40, 80 and 128 bands. It also checks entire 80-band tensors for seeded audio, silence, impulse, sine and the ALSA speech fixture. Padding must stay zero. The C++ host still runs FFTW.

### Phase 7 performance review

On the development machine, three six-pair NPU timing runs on 120 seconds of speech showed 5.3–6.4% higher median wall time for the hybrid than the default C++ executable. One additional six-pair comparison kept the same hybrid host and substituted the C++ implementations of the three new functions. Its median was 608.6 ms with C++ preprocessing and 699.4 ms with Blood. The magnitude varied and the slowdown did not reproduce in an isolated synthetic preprocessing loop. Profile real feature preparation and inference separately before considering a default switch. No performance advantage is established.

### Phase 7.5 optimization

Profiling found that repeatedly reading the NPU input tensor during normalization dominated the original preprocessing cost. Both implementations now reuse a CPU scratch vector for the utterance and copy each completed chunk to the NPU once. An 80 × 800 float tensor needs 256,000 bytes. CPU inference still uses the input tensor directly.

Blood prepares eight 512-sample frames per call and filters eight power spectra per call. Each SIMD lane handles one independent frame in the mel loop. This preserves the sparse accumulation order, single-precision logarithm and exact tensor values. Windowing instead uses eight adjacent samples per vector. FFTW reuses an aligned plan. Scalar functions cover the final zero to seven frames. The two batched functions reduce the 1,600 window and mel calls per full chunk to 200. No worker threads, fast math or disabled bounds checks are needed.

DS4 took nine turns for mel8 and eight for window8. Use `std.simd.f32x8.mul`, `.sub`, `.add` and `.div` explicitly. The hot-path test uses `std.perf.heap_allocs()` and `std.perf.buffer_copies()` around the calls, before assertions. From blood/ with the local SDK on PATH, run `blood profile lulabye --prove` for bounds and overflow checks and `blood profile lulabye --static --cdylib --release` for emitted code. The compiler proved the vector loads and store in window8. Retain the runtime check for data-dependent sparse bin loads.

On the development machine `just blood-bench` measured 1,298 µs for C++, 1,018 µs for scalar Blood and 658 µs for SIMD Blood per synthetic eight-second clip. This excludes device access and model inference. The recipe rotates the three paths, checks all output values, and reports nine-round medians. Repeat on an idle system before adopting a change.

Blood 0.0.19 produced identical static archives for the original release, explicit opt 3, thin LTO and full LTO trials. Static libraries do not support the compiler's PGO mode. A separately trained shared library measured 661 µs for SIMD, within run-to-run variation. Keep the static release build. Recheck these results after compiler updates.

### Phase 8 native real FFT

`just blood-fft` builds a separate file worker. It drops the FFTW headers and runtime dependency for this target. It still uses the C++ host, OpenVINO, libsndfile, TOML and system math. Prepare the models as above. The comparison tests need FFTW, FFmpeg and ALSA speech samples. The numerical suite runs without a device.

```sh
just blood-fft
./lulabye-blood-fft file sample.wav --device CTC
just test-blood-fft
just build
just blood-fft-parity CTC
just blood
just blood-fft-timing
```

Each SIMD lane transforms one 512-sample real frame. The kernel fuses bit reversal with the first two stages, exploits conjugate symmetry and uses explicit fused multiply-adds. It writes 257 bins in the order consumed by the eight-frame mel kernel. The host caches the Blood twiddle table once. The final batch runs all lanes and normalization clears unused frames. Unit tests check malformed dimensions and the hot path's heap allocation and buffer copy counters.

The original FFTW path retains its exact checks. The new comparison accepts absolute error up to `1e-4 + 1e-4 * abs(reference)` for each complex component, power and normalized feature. Padding must be exactly zero. The staged path starts with NaNs in scratch memory and must match direct input exactly. Silence, impulse, sine, all eight tail lengths, seeded noise and speech passed. On 7.2 seconds of public speech the largest normalized error was 4.81e-5 or less. Raw and formatted transcripts matched C++ on CPU and NPU, including 120 seconds of repeated speech. Long NPU peak RSS was 96.6 MB for the native worker and 101.9 MB for C++. CPU runs exceeded the 200 MB NPU budget.

The table shows development machine medians. The timing recipe compares the two Blood workers with six alternating NPU pairs per sample.

| Work | Blood with FFTW | Native Blood |
| --- | ---: | ---: |
| FFT and power for eight frames | 3.94 µs | 2.65 µs |
| Speech preprocessing | 603 µs | 479 µs |
| 120 s NPU process, first run | 552.9 ms | 535.0 ms |
| 120 s NPU process, second run | 554.0 ms | 563.8 ms |

The FFT and mel stage fell from about 40 ms to 33–34 ms in both long runs. Whole-process timing varied enough to reverse the result. Keep the native path opt-in while testing additional speakers and repeated device runs.

### Extending the work

Run `just blood-wave fft8` to replay from a stub. Review the generated source before running `just blood-trial WORKTREE`. The first DS4 implementation passed the Blood tests in 11 turns. Its packed 256-point algorithm missed the normalized sine tolerance on one value (absolute error 0.000113465). The revised contract describes the reviewed real transform and rounding order. Keep the independent FFTW comparison in the trial.

One replay searched earlier build experiments outside its worktree and timed out. The runner now explicitly restricts source searches in the prompt. The prompt alone cannot enforce filesystem isolation. With the revised instructions and bit-reversal example, DS4 finished in 13 turns with zero tool errors. Its library passed the independent comparisons and measured 2.90 µs per eight frames against 3.95 µs for FFTW. The reviewed kernel remains in the checkout.

For each new kernel write a failing test and a file heading in SPEC.md. Extend the runner's allowlist and stub generation for the signature. Keep one file per worker. Record turns, tool errors, retries and independent parity failures. Add a reproducer for each failure before increasing scope.

## Timing

`just blood-timing` enables `LULABYE_PROFILE=1` for both processes. The columns show chunk selection, windowing plus FFT and mel processing, normalization plus device copy, model inference including length setup, and token decoding plus assembly. Each column is an independent median. Wall time includes model loading and process overhead. Set the variable manually for aggregate millisecond counters on stderr. No sample data or transcript is included in those counters.

For comparisons with saved binaries, use `python3 blood/timing.py --reference PATH --candidate PATH sample.wav`. Each binary must have access to the same prepared ctc directory beside it. Older builds can still provide wall time without stage counters. A six-pair run on two minutes of repeated public speech measured 861 ms for the original hybrid and 470 ms for the optimized hybrid. Normalization plus copy fell from 337 to 4.65 ms. In another paired run, scalar Blood with the CPU buffer took 629 ms and SIMD took 606 ms. Device timing varies across runs. Compare the two measurements within each pair.

Run `just blood-timing` after building both executables and preparing CTC on NPU. It runs one warmup per binary, then six measured pairs in alternating order for each public sample. It checks exact raw output and enforces the memory limit. This measures process wall time including model load. Keep the machine idle and compare multiple runs before attributing a change to a kernel. Both C++ hosts use -O3 with NDEBUG. The reference also links the optional development Whisper libraries.


## Results for phases 9–14

### Fusion and compiler checks

`just test-blood-fft` compares FFTW, split and fused transforms. The fused kernel reduces up to 300 calls to one per chunk, before normalization. Split and fused outputs must be identical. After reordering the first stage for sequential writes and inlining bit reversal, the split worker was faster in repeated local speech tests. One run measured 605 µs for FFTW, 476 µs split and 514 µs fused. The FFT hybrid defaults to split. Use `LULABYE_FUSED=1 just blood-fft-parity CTC` to exercise fusion. The standalone worker uses the fused Blood driver internally.

Run `just blood-prove` to inspect arithmetic and bounds proofs. The outer fused loop has 12 proved operations in the pinned compiler. Keep dynamic FFT and sparse mel access checks. Allocation and copy counter tests cover the hot kernels. DS4 reproduced fusion in six turns and PCM decoding in ten. Both reviewed trial builds passed differential testing. Run `just blood-wave fused` or `just blood-wave wav`, inspect the diff and follow the printed `just blood-trial` command. A passing replay measures a specific task and prompt.

### Runtime decision

`just blood-runtime graph` counts the imported OpenVINO graph before device compilation. It has 5318 nodes across 36 operator kinds, including 193 MatMul, 35 Convolution and 16 GroupConvolution nodes. Constants occupy about 59.65 MB. `just blood-runtime CPU` and `just blood-runtime NPU` measure local blob import, first inference and 20 warm requests with identical synthetic inputs. This C++ utility is separate from the worker. Warm medians were 34.1 ms on Intel Core 5 320 and 14.5 ms on Intel AI Boost. NPU first inference took 78.4 ms.

At phase 14 we kept OpenVINO. Phase 35 removed it from deployment. Replacing it would require a graph importer or offline lowering step, operator implementations, scheduling and buffer reuse, precision validation, and hardware-specific compilation and dispatch. An alternative must first pass layer comparisons, transcript checks, cold and warm timing and the NPU memory cap. Phases 23–27 subsequently implemented a file-only CPU backend. NPU dispatch remains in OpenVINO.

The mapped standalone worker matched all eight named ALSA speaker clips plus three lengths around 128000 samples, on CPU and NPU, formatted and raw. Repeated speech at 120 seconds peaked at 68.3 MB on NPU against 101.7 MB for the reference. CPU exceeded the NPU budget at roughly 259 MB. In two final six-pair NPU runs the long medians went from 628 to 510 ms and 661 to 565 ms. Before read-only mapping the paired results varied in direction. One isolated short-file comparison measured 90.3 ms with a heap read and 85.3 ms with mapping. System load and device timings varied substantially. Recheck on representative speech before changing defaults.

`LULABYE_PROFILE=1` reports aggregate stage times. For the standalone worker the FFT column includes fused window and mel processing, the normalization column includes length setup, and decoding includes the output tensor copy. No transcript is printed by profiling.
