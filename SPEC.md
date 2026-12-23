# LulaBye Blood implementation

## Invariants

The root C++ program is the behavioral reference. The Blood release must leave the active installation, personal model caches, user settings and shortcuts unchanged during tests. All production and reference speech inference requires an Intel NPU. Reject CPU and hybrid selection. Treat transcripts as private. Only use synthetic data and the ALSA fixture in workers.

Each pi-wave kernel worker owns one file in blood/. Keep signatures fixed, use namespace lulabye, no allocation, no unsafe code, no imports, no extra dependencies. Use blood guide language for syntax. let is mutable, indices and len() are u64, use 0.0 for floats, x.to_u32() for conversion, and mut at mutable call sites. Read the matching _tests.blood. Run the provided gate from the repository root. Never weaken tests.

## 1. Shared Data Contracts

The host validates the model and owns all buffers. Slice arguments cross the C ABI as pointer and element count. Output is disjoint from inputs. All counts fit u64. The exported functions are deterministic and synchronous and retain no addresses. Inputs are finite. A request processes one mono 16 kHz recording, 4,000 through 1,920,000 samples inclusive. Reject silence, incomplete reads, other channel counts and rates. Stop on errors with nonzero status and no transcript on stdout.

### `blood/collapse.blood`

Implement lb_collapse. scores contains row-major logits, classes in 1..65537, final class is blank. Host supplies whole rows and ids capacity at least row count. frames counts valid feature frames (0..800). Visit min(rows, (frames + 3) / 4) rows. Select the first maximum, including for negative ties. Emit each nonblank id once per consecutive run. Blank resets repetition. Return count, leaving unused output untouched. Id zero is ordinary here. The Blood assembler skips tokens spelled <unk> after collapse, joins pieces without separators and replaces U+2581 with space. Reset every chunk.

#### Tests
- Repeat across blank, padding, first maximum, partial frame, untouched tail.

### `blood/cut.blood`

Implement lb_cut. Return input length if <=128000 samples. Otherwise inspect candidate ends starting at min(128000, length - 4000), subtracting 160 while end > 96000. Sum squares of the preceding 960 samples in ascending order using f32. Only strictly smaller energy wins, so ties prefer the latest end. Return winning end minus 480. No heap or slicing copies.

#### Tests
- Exact window, short tail, tie, isolated quiet interval, lower bound.

### `blood/window.blood`

Implement lb_window. For each i from 0 through 399 use p = center + i - 200, checking for unsigned underflow before subtracting. center is the sample offset of a feature frame, at most 128000. Write zero for p outside audio. Otherwise write weights[i] times (audio[p] minus 0.97 times the preceding sample, using zero when p is zero), in f32. Set frame[400..512] to zero. Inputs have 400 weights and 512 output floats. Consult the successful collapse and cut examples. Explicitly type the coefficient as f32 if needed.

#### Tests
- Beginning, end, nonzero predecessor outside the window and stale FFT padding.

### `blood/assemble.blood`

Implement lb_assemble. Inputs are already collapsed ids, a flat byte vocabulary and u64 offsets with one final sentinel. Piece i spans offsets[i] up to offsets[i+1] exclusive. Require at least two offsets, first zero, nondecreasing, final equal to bytes.len(). Reject any id outside the table. Collapse already removed blanks. Skip only whole pieces exactly equal to ASCII <unk>, regardless of id. Preserve all other bytes in order including repetitions and empty pieces.

Use output as scratch for the concatenation, then compact in place, replacing each U+2581 (226,150,129) with one ASCII space even across token boundaries. No trimming or extra spaces. Validate UTF-8 of the combined result, including overlong, surrogate and truncated sequences. Prefer std.bytes.validate_utf8. Return final byte length or std.u64.MAX on invalid data or insufficient scratch (capacity must cover the joined bytes before compaction, excluding unknowns). No trap. Host ignores scratch on failure and consumes only the returned prefix on success.

#### Tests
- Reordered ids, unknowns, split UTF-8 and markers, empty output, malformed bytes, bad offsets, invalid ids and insufficient capacity.

### `blood/cleanup.blood`

Implement lb_cleanup byte-for-byte following the algorithm below. The host bypasses this function for raw mode. flags bit 0 enables capitalization and bit 1 enables punctuation. Input and vocabulary are valid UTF-8. rules is a flat byte buffer of alternating key and value slices. offsets starts at zero, ends at rules.len(), has odd length >=1 and must strictly increase. [0] is an empty table. Return std.u64.MAX for malformed offsets. Return std.u64.MAX - 1 on insufficient output capacity, host retries. Otherwise return bytes used. Never trap. Avoid allocation, including std.bytes.of_str in the kernel. Use literal str.len() and .byte(i) for comparisons to constants.

- Word bytes are ASCII letters, digits, underscore and all bytes >=128. Space means ASCII 9 through 13 or 32. Skip runs of whitespace. At each remaining position take the longest ASCII-case-insensitive key matching the exact bytes there, provided the next byte is absent or nonword. First equal-length rule wins. The host appends spoken punctuation rules when enabled. Emit the value as one token without recursive replacement. Without a match take a full word run or one nonword byte.
- Insert one space before a token if output exists and the preceding source byte was whitespace, except before one-byte marks . , ? ! : ; . Preserve adjacency otherwise.
- Begin with start=true, question=false. For each token starting with a word byte, if start record sentence offset at current output length after spacing. A greeting applies only with punctuation enabled, !start and at most 24 output bytes since sentence offset. Compare the output from that offset, stripping trailing spaces and commas, case-insensitively to hey, hi, hello, dude, you dude, yo dude, hey dude.
- At start or after a greeting, set question to whether the complete current token equals one of who what where when why how which can could would should will is are was were do does did has have (ASCII insensitive). If greeting and question and output ends in a space but not comma-space, insert a comma before that space. With capitalization enabled uppercase the first ASCII letter at byte zero only for unreplaced tokens at start or equal to i. Set start=false for every word token.
- Append token. Reset start on standalone ! or ? or standalone period followed in source by literal space or end. After scanning, if punctuation enabled and output ends in a word byte append ? if question else period.

#### Tests
- Overlaps, UTF-8 boundaries, longest phrase, question detection, whitespace, flags, invalid offsets and capacity.

### `blood/normalize.blood`

Implement lb_normalize in place. Require stride > 0, nonempty data length divisible by stride and 2 <= count <= stride. Return 0 on invalid dimensions, without writing. Each contiguous row has stride elements. Sum the first count f32 values in ascending order using f64, divide by count for mean. Sum squared f64 deviations in ascending order, scale = std.f64.sqrt(sum / (count - 1).to_f64()) + 0.00001. Write each normalized (value - mean) / scale as f32. Clear all remaining padding to zero. Return 1. Use .to_f64() and .to_f32(). No reassociation.

#### Tests
- Constant and varying rows, minimum count, padding and invalid dimensions.

### `blood/filterbank.blood`

Implement lb_filterbank. For N bands require edges length N+2 and offsets length N+1, N>=1. Return 0 on invalid dimensions or too little bin/weight space, 1 on success. Host provides 512 slots for bins and weights. First compute Slaney edges in f64, using step = std.f64.ln(6.4) / 27.0 and m = b.to_f64() * (15.0 + std.f64.ln(8.0) / step) / (N+1).to_f64(). Store (m * 200.0 / 3.0 if m < 15.0 else 1000.0 * std.f64.exp(step * (m-15.0))) rounded to f32. Then for each band b let l,m,r be edges b,b+1,b+2. In ascending k=1..256 inclusive for l < hz = k.to_f32() * 31.25 < r, append k as u32 and triangular weight std.f32.min((hz-l)/(m-l),(r-hz)/(r-m)), using only f32. offsets[0]=0, offsets[b+1]=cumulative count. Do not touch unused slots. No allocations.

#### Tests
- 80 bands, first bins and edges, last edge and total count, undersized buffers.

### `blood/mel.blood`

Implement lb_mel for a single frame. Host passes nonnegative FFT power and the sparse table from lb_filterbank. N = edges.len()-2 positive, offsets.len()==N+1, offsets[0]==0. data is a nonempty flat [N,stride] matrix with stride=data.len()/N, exact division and t < stride. For each band b in ascending order sum power[bins[i].to_u64()] * weights[i] as f32 in order over offsets[b] <= i < offsets[b+1]. Use separate multiply and add. Set only data[b*stride+t] to Libm.logf(sum * 2.0 / (edges[b+2]-edges[b]) + 0.000000059604644775390625) in f32. Use the declared Libm service in math.blood for exact single-precision parity. Return 1. Return 0 on invalid dimensions, decreasing offsets, out-of-bounds bin or table indices or nonpositive band width, never trap. No allocations. Ignore unused table capacity.

#### Tests
- Sparse weighted sum, log floor, column stride and bounds.

### `blood/mel8.blood`

Implement lb_mel8 for 8 adjacent frames, matching mel.blood exactly, including Libm.logf and the same validations. Power is bin-major with 8 adjacent f32 entries per bin, length positive and divisible by 8. Check t <= stride and stride - t >= 8 before subtracting or adding. Only write columns t..t+7 in each band. Return 1 success or 0 for malformed dimensions, offsets, widths or bin indices. No allocations. Performance requirement: vectorize across frames with std.simd.f32x8.load_slice(power, bin*8), .splat(weight), ordinary SIMD multiply, add in ascending sparse table order (no FMA), scale then divide then add floor, .to_array for scalar Libm.logf per lane. Do not reorder the sum. No per-lane sparse rescanning. Use blood show std.simd.f32x8.load_slice etc. Do not suppress checks.

#### Tests
- Distinct lanes, output stride and bounds. Independent native tensor equality and paired speed measurements required before deployment.

### `blood/window8.blood`

Implement lb_window8 for 8 frames with centers center + t*160 (0<=t<8), outputs concatenated 8 x 512. Must match window.blood exactly, including padding. Return 0 if center > 128000 or weights length !=400 or frames length !=4096, else 1. No allocation. Performance: split out the usual interior case when frame center >200 and center+200 <= audio.len(). Use std.simd.f32x8.load_slice, .mul, .sub, .splat(0.97), .store_slice(v, mut frames, index) for 8 adjacent samples within each such frame, no FMA. Use plain scalar boundary code where needed. Never call an @export from inside this kernel. Consult mel8.blood and window.blood. Preserve zero padding. Use a tiny @inline helper if useful. Gate on native exact parity and measured speed.

#### Tests
- Nonconstant audio and weights across start and end of clip, zero padding, invalid dimensions.

### `blood/fft8.blood`

Implement the shared run_fft8 body behind the exported wrapper. With diagnostic=false only power is required. Ignore the two one-element diagnostic slices and skip writes to them. With diagnostic=true enforce all output lengths and write all three arrays.

Implement lb_fft8, an allocation-free real 512-point forward FFT of 8 independent frames. Validate exact lengths before writing. frames is 8 consecutive 512-float frames, table is 514 floats from twiddles.blood containing interleaved cos and negative sin for k=0..256. Each of re, im and power has 2056 floats. Output index 8*k+lane for positive spectrum k=0..256 inclusive. Forward DFT, unscaled, negative sign. Imaginary DC and Nyquist exactly zero. Write power = re*re+im*im. Return 0 for wrong sizes, 1 for success.

Use std.simd.f32x8 across 8 independent frames. Use explicit .add .sub .mul .splat .fma .neg .load_slice .store_slice. No heap, copies, trig or external calls. The packed even/odd complex variant failed the normalized sine tolerance. Use a 512-point radix-2 real transform with conjugate symmetry instead. Keep two [f32;4096] arrays for real and imaginary scratch, bin-major. Fuse bit reversal with the first two stages. For n in 0..128, read a,b,c,d from sample offsets n plus 0,128,256,384 of each frame. To reverse seven bits use a private helper with u64 counters, repeating r = r * 2 + ((n >> i) & 1) for i from 0 through 6. At group reverse7(n)*4 store the first three bins of this four-point FFT: (a+c)+(b+d), (a-c)+i*(d-b), (a+c)-(b+d). Initialize imaginary DC and Nyquist to zero.

For stage lengths L doubling from 8 through 512, each group of L bins has two half spectra A and B. For j from 0 through L/4 inclusive compute V = B[j] times table[j*(512/L)]. Use f32x8.fma(br,wr,neg(mul(bi,wi))) and fma(br,wi,mul(bi,wr)). Store A[j]+V at j and conjugate(A[j]-V) at L/2-j. Read both inputs before writing either. Use separate multiply and add for final power. Keep all checks. Use blood show std.simd.f32x8.fma to verify syntax.

#### Tests
- Independent lanes with constants, impulses, alternating signs, sine, silence, malformed sizes and zero allocations.

Native FFT acceptance uses absolute error <= 1e-4 + 1e-4 * abs(reference) per real component, imaginary component, power and normalized feature, with zero padding and finite values required. The existing FFTW path retains exact equality. Test silence, impulse, sine, deterministic noise, all eight tail lengths and the ALSA sequence. Compare CPU and NPU transcripts exactly before changing defaults.

## Performance and correctness gates

- The NPU host normalizes in reusable CPU memory before a single contiguous copy per chunk. Test with stale scratch data and require zero padding. The FFTW path reuses its plan with aligned frame starts and handles trailing frames with scalar code. The native FFT path computes a full final batch and discards padded lanes during normalization.
- Require exact agreement with the scalar C++ features for these kernels. Keep bounds, overflow and alias checks. Do not use fast math, approximate logs or reassociated sums. SIMD lanes represent independent frames or samples. Test heap allocation and buffer copy counters in the Blood kernels independently of host allocations.
- A worker passes its local gate only after release tests, check and lint. Review the patch and run `just blood-trial PATH` against the printed worktree before adopting a performance change. The trial must pass the native parity harness and compare all output values before reporting timings. Compare medians on the same host, inspect any slowdown above 5%, then verify long and short CPU and NPU transcripts. No automatic landing.

## Full implementation acceptance

1. File CLI: file PATH [--device CTC] [--raw]. Default CTC uses NPU. Import ctc/NPU.blob, validate the token table and final blank. A missing model fails. Trim ASCII space, tab, CR and LF at both ends. Empty text fails. Print one transcript plus LF. Diagnostics go to stderr.
2. Features: 160 sample hop, ceil length, centered 400-point Hann (denominator 399), pre-emphasis 0.97 with zero boundary, 512 real FFT, squared magnitude, NeMo mel weights and log floor 2^-24 as in ctc.hpp. Normalize each band using sample variance plus 1e-5 after square root. Zero pad [1,bands,800]. Pass true frame length as model i32 or i64. Before replacing FFTW compare per-element error against C++ on silence, impulse, sine and speech, starting with absolute tolerance 1e-4 plus relative 1e-4. Require exact transcripts too.
3. Append nonempty chunk text with one space if needed. Raw bypasses configuration. Otherwise follow cleanup.hpp, including longest whole phrases first, ASCII case, preserved replacement spelling, spoken marks, direct questions, greetings and pronoun I. Honor LULABYE_CONFIG then XDG and home overrides. Test malformed entries and embedded controls.
4. Desktop milestone: lock before detach, accept stop while loading, stop and reap recorder on failure or 120 s timeout. No idle service. Never type C0 or DEL. Preserve pipe-only level delivery, noninteractive privacy, no implicit clipboard and no Enter. Keep dust optional and isolated. Exercise just test, test-dust and benchmark against the candidate before enabling desktop use.
5. Release requires isolated install/upgrade/removal, reference and candidate comparisons on the real NPU on identical inputs, and <=200,000,000 bytes worker peak RSS for two minutes on NPU excluding preparation and helpers. Compare cold and warm runs separately. Investigate >5% median wall-time regression against paired C++ trials. Optional Whisper is out of scope for CTC parity.

### `blood/fused.blood`

Implement lb_fused in one pass over batches of eight frames. Require 161..128000 samples, 800 output slots per band and at least one band. Call run_window8 with sample center t*160, run_fft8 with diagnostic=false and one-element diagnostic scratch slices to suppress complex output and run_mel8 with frame index t. Reuse [f32;4096] frames and [f32;2056] power. Return 0 on any rejected input, otherwise 1. Caller discards failures and normalizes true frames, clearing unused lanes. Require zero heap allocations and buffer copies. Match the separate kernels exactly, including with stale device staging memory.

### `blood/wav.blood`

lb_wav accepts a complete RIFF WAVE byte slice (maximum 16 MiB) and mutable f32 output. Require exact RIFF length, one fmt before one data chunk, PCM format 1, 16 kHz mono, 8/16/24/32 bits, matching byte rate and block alignment. Skip unknown chunks and respect odd padding. Reject incomplete, empty, partial samples, insufficient output or more than 1920000 samples. Validate before writing, returning 0 on rejection. Return the frame count on success. Map unsigned 8-bit around 128 and signed little-endian PCM around zero, dividing by 2^(bits-1). Compare all values with libsndfile.

## Development reference worker

Build the lulabye-native worker with just blood-native. Blood controls the inference request via an explicit Inference service. Use the OpenVINO C ABI with opaque handles and defer release. Require [1,80,800] f32 and one i32 or i64 length input, [1,200,1025] f32 output and 1025 sequential vocabulary entries ending with <blk>. Return failure for unusable assets, short or silent audio, an empty transcript, invalid UTF-8 or any buffer overflow. For prepare-ctc NPU, lock the destination, reshape the trusted model for [1,80,800] and [1], export to staging and reimport before atomic replacement. Failure or contention must leave an existing blob unchanged. Never import an untrusted model.

The CLI supports file, hold, toggle, start, stop, doctor and --help. Default to CTC and reject explicit CTC-CPU. Resolve model paths relative to the binary. --raw skips configuration. Read LULABYE_CONFIG first, then the XDG or HOME config, then the checkout. Parse TOML 1.0 with the locked Blood library. Match reference defaults for capitalize and punctuate. Sort replacement keys lexicographically before resolving equal-length ties. Reject invalid syntax, duplicate keys and empty or non-string replacement values. Bound configuration and formatted output to 1 MiB each.

Use lb_wav for supported integer PCM and libsndfile as a compatibility fallback. Enforce mono 16 kHz and 4000..1920000 frames on both paths. Require identical successful transcripts and matching failure outcomes against C++ on public speech, synthetic speech, boundary cases, noise, audio formats and configuration fixtures on NPU. Require no new Blood heap allocations inside the chunk loop. Measure total worker RSS separately.

Hold uses the existing marker. A released marker before startup must cause a no-op. Share the desktop locks and stop file. Capture in anonymous memory with a 120 second deadline. Kill and reap the recorder on failure. Suppress transcript logging when recording. Route --type to wtype stdin with no newline and no clipboard fallback. Reject C0, DEL and malformed UTF-8. Pipe only amplitude bytes to the optional renderer. Keep tests independent of a real microphone, display or clipboard.

### `blood/best.blood`

lb_best takes one 1025-element finite f32 CTC row. Return std.u64.MAX for any other length. Return the first highest index including blank at index 1024, treating negative scores and ties exactly like a scalar strict-greater scan. Use std.simd.f32x8 over the first 1024 scores, track earliest winning indices per lane with .select and exact f32 indices and merge all lanes by score then smallest index. No heap allocations, copies or unchecked operations.


### Historical CPU operator experiments

Keep experimental kernels outside the installed worker. Compare projection outputs against single-threaded OpenVINO FP32 on identical weights and inputs for 176×176, 176×704 and 704×176. Report normalization error with epsilon 1e-5, timing medians and whether packing and dispatch are included. Require end-to-end transcript, memory and latency checks before adopting any replacement.

### Phase 22.5 · Optional blood overlay

Keep dust as the fallback. Prefer LULABYE_ANIMATION over the XDG user animation file. Both styles must use the same click-through strips, level pipe, bounded lifetime and fade. Scatter impacts throughout the lower half of each side. Begin with three separated groups per side. Divide the lower half into five equal bands. In each following group of 15 side hits, distribute 1, 2, 3, 4 and 5 hits respectively from the midpoint down. Scatter additional independent impacts across the full width of the bottom 10%. Keep the interior above this strip transparent, including on short windows. Dust retains its original geometry. Keep satellite specks anchored as larger stains drain and retire each burst after 4.5 seconds. Keep the top half transparent. Use logical coordinates at both buffer scales, premultiplied alpha, level-responsive spray, detached drops and impact-driven ripples and splashes. Evaluate by elapsed time so skipped frames do not change trajectories. Test with synthetic levels and a private compositor via `just test-dust`.

The approximation in flow.hpp uses [Laan et al., Table S1](https://pure.uva.nl/ws/files/2646604/167484_Bloodstain_Pattern_Analysis_suppl._2.pdf) for a representative density and surface tension. These yield a capillary length of about 2.4 mm. [Blood rheology](https://www.sciencedirect.com/science/article/pii/S0379073816302274) informs the contrast between clinging specks and running drops. [Liquid pool impact research](https://pubs.aip.org/aip/pof/article-abstract/36/9/092129/3314634/Splashing-impact-of-a-falling-liquid-drop) informs the crater, moving rim and rebound. Gravity is scaled to window height and damping is artistic. No quantitative flow prediction is intended.

Choose a fresh seed for each recording. For the same seed, size, time and level, require identical pixels even after skipping frames. Different seeds must vary the rendered output. Sample the release schedule once per session. Keep each downward trail attached to its original stain and keep overlapping drops and their wakes independent.

## Phases 23–27 · Experimental CPU engine (retired in phase 34)

- Keep the installed desktop backend independent. Compare short NPU latency to the optimized checkout with `just blood-short` on 1.5, 3 and 7 seconds of public audio. Require identical raw output. The goal is a consistent 15% reduction in whole-process median wall time. Phase 24 did not meet it.
- Use [operator tickets](operators/PLAN.md) for DS4. Require release tests, check and lint in the isolated worktree. Independently compare stable softmax, SiLU, scaled residual and padded 31-tap grouped convolution against NumPy at absolute and relative tolerance 1e-5. Prefer prevalidated input rows and 16-column panels. Preserve projection accumulation order and handle all supported row counts.
- Pack only the SHA256-pinned model. Use input [1,80,800], one true frame count and ceil(frames/4) valid output rows. Relative attention uses four 44-channel heads, position row 199-i+j and a valid-key mask. Zero invalid attention outputs and masked gated convolution inputs. Compare each of 16 blocks with the ONNX Runtime CPU reference at 25, 353 and 800 frames, with absolute and relative tolerance 1e-4.
- Check the chained engine independently. Require identical winning indices on every valid frame and finite normalized log probabilities within 1e-3 absolute plus 1e-4 relative error. Require exact results and matching rejections in all file comparison suites. The CPU executable may link libc, libm and libsndfile. Keep OpenVINO, ONNX Runtime and Python outside runtime inference. Reuse heap buffers and check the per-chunk Blood allocation count.

## Phase 27.5 · Bounded CPU parallelism (retired in phase 34)

- Accept one through four concurrent inference tasks, default four. Bypass the task pool when the batch has one chunk. Share read-only model data and partition scratch into disjoint 704,000-float slices. Join the entire batch before decoding in input order. Reject invalid limits, model failures and allocation counter changes without emitting partial output.
- Keep the original scalar accumulation order within each attention score and convolution filter. Apply softmax only to valid keys. Zero masked values before depthwise convolution. Discard only complete 20-row padding tiles, and include every position from 200 minus the valid length through 198 plus the valid length.
- Test mixed speech and partial batches under each worker limit in raw and formatted modes. Compare engine logits after normalization and winning indices with the existing CPU oracle across short inputs and SIMD, projection and full-length boundaries. Require untouched invalid output rows.
- Profile full-chunk stages independently from whole-process timings. Compare matched raw output in every timing run. Include at least one warmup and five measured runs per mode, with model load included. Report median wall time and peak RSS together.

## Phase 28 · Direct Intel NPU file inference

- Build `lulabye-npu` separately. Support `file AUDIO [--device CTC] [--raw]`. Never fall back to CPU or OpenVINO. Keep model preparation and desktop delivery separate.
- Accept only a trusted local NPU cache. Check the ELF marker, 136-byte trailer extent, little-endian native byte count and OVNPU suffix before driver initialization. Keep the mapping alive through graph destruction. Reject unsupported graph versions, initialization stages, layouts, types and dimensions before inference.
- Require the fixed device tensor order of f32 [1,80,800], i64 [1], f32 [1,200,1025]. Reuse the synchronous command list and all three buffers. Compare only the first ceil(frames/4) rows. Never decode stale padding.
- Run `just test-blood-npu` on hardware. Verify the Intel NPU driver loads without OpenVINO in the candidate, malformed caches fail before driver loading, valid scores match OpenVINO bit for bit across alternating lengths, and all public CLI comparisons match C++. Keep the 200 MB NPU budget and paired timing criteria above.

## Phase 29 · NPU startup and independent device compilation

- Map a read-only cache descriptor with PROT_READ and MAP_SHARED. Producers must replace the file atomically. Never truncate or modify an active cache in place. Verify the cache checksum survives inference.
- Bind three non-overlapping, 64-byte-aligned tensor regions in one Level Zero host allocation. Synchronize before reuse, destroy the command list, queue and graph before freeing the allocation, then destroy the context. Report connection, creation, setup and close times separately under LULABYE_PROFILE.
- Accept the Phase 28 cache and the isolated native cache. The latter is an ELF followed by an eight-byte little-endian native length and ASCII LBNPU. Reject unknown suffixes and inconsistent lengths before initializing the driver.
- Convert the pinned ONNX model to fixed-shape IR separately. Before device compilation verify SHA-256 over the exact IR packet. Require the driver to support NGRAPH_LITE. Permit the two Intel NPU compiler libraries in this process and check that the OpenVINO core and plugin stay unloaded. Keep the compiler out of the worker process.
- Reimport the result through the candidate's tensor checks before atomically replacing the isolated cache. Preserve the previous cache on lock contention, invalid IR or compilation failure. Run the score and CLI suites separately on each graph. A native cache remains trusted local executable input.

## Phase 30 · Direct desktop dictation (historical 0.1.0-8 package)

- Share CLI validation, capture, state locks, delivery, configuration, doctor and cache discovery with the existing Blood worker. Use Level Zero for default and explicit CTC requests. A missing or rejected graph must fail without invoking the OpenVINO helper or delivering text.
- Only preparation and explicit CTC-CPU operation may invoke the sibling lulabye-native. Preserve validated arguments and the environment across exec. The adapter must continue to accept only toggle, start and stop.
- Test hold, toggle, start, stop, microphone failure and failed typing under private runtime and output paths. Compare public audio with the C++ reference. Verify real typing and clipboard inside an isolated compositor.
- Time from removal of the hold marker to receipt of the final expected byte in a private terminal. Report per-duration medians over six alternating matched pairs after warmup. Keep file timing separate.
- Verify packaging in a private pacman root, including fresh NPU preparation, explicit CPU, reinstall and rollback to 0.1.0-7. Retain both archive digests. Check installed package integrity, cached graph, loaded libraries and public transcript after an authorized upgrade.

## Phases 31–35 · Current desktop release

31. Measure release to final typed byte in private Sway on public fixtures with the overlay disabled. Verify exact text and report six alternating pairs after warmup per duration. Check early release, recorder shutdown and failed delivery.
32. Own the Level Zero graph lifetime in Blood. Check ABI layout against pinned headers at build time. Compare all valid scores bit for bit with the NPU reference. Reject invalid graphs and release partially initialized resources.
33. Paint both effects in Blood. Keep Wayland input and window geometry in the C host. Test deterministic replay, alpha, fade, denser lower splatter, bottom spray and private compositor delivery. Pixel identity with the former random generator is unnecessary.
34. Accept only CTC on Intel NPU in the Blood desktop and file workers. Reject CPU and hybrid requests before capture. Never launch a helper to recover from device or graph failure.
35. Ship a trusted native graph and tokens with checksums. Keep the SDK, compiler, ONNX model and OpenVINO helper out of the package. Validate the graph on doctor and prepare-ctc NPU. Test from an empty cache and verify Intel NPU library loading, absence of OpenVINO and the two-minute RSS limit. Exercise upgrade from 0.1.0-8, reinstall, rollback and removal in a private pacman root before deployment.

## Phases 36–40 · Model selection and deployment

36. Select two utterances per reader from checksum-pinned LibriSpeech clean and other splits using the lowest SHA-256 values of utterance IDs. Compare identical WAVs, lowercase English, collapse apostrophes, and count word insertions, deletions and substitutions. Report total errors divided by total reference words. Stop on any process failure. Automated recipes must never send audio to a transcription service.
37. Require 80 mel bands, up to 800 frames, 1,025 scores per row, final blank and the pinned vocabulary. Compare every valid score in the fixture suite against the independent NPU oracle. Accept the larger IR only during offline preparation. Retain the 128 MiB native graph limit.
38. Report file wall time and peak worker RSS separately from release-to-text latency. For different weights, verify each delivery against its own file transcript and report both byte counts. Pair readers when bootstrapping accuracy differences. Use energy counters only when available.
39. Score floating-point and quantized candidates over the full selection set. Reject incompatible graphs before publishing a cache. Treat the export precision and compiled graph size as separate properties.
40. Require lower WER on the selection set and a separate validation set with no overlapping readers. Test the actual release and rollback packages. Enforce a 200,000,000 byte peak RSS limit for two-minute dictation. Exclude offline preparation, helper processes and external driver allocations. Keep all inference on Intel NPU.

For inputs of at least 4,000 samples, reject exact silence. When at least 16,000 consecutive zeros end a recording, keep 4,000 after the last nonzero sample before chunking. Preserve every nonzero sample regardless of amplitude. Test both zero padding and repeated speech at 127,999, 128,000 and 128,001 samples. The FFT rounds the imaginary twiddle products before both fused multiply-adds.
