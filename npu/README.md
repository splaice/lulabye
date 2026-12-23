# Direct Intel NPU inference

The Blood file worker shares the desktop inference code and reuses the existing audio reader, feature extraction, chunk loop, decoder and formatter. Blood checks the cache envelope and owns the request lifetime. Blood in `level_zero.blood` uses `@indirect` inside the unsafe boundary to call the Intel graph extension through its function table, validates the device tensors and submits a reusable synchronous command list. At build time `abi.c` checks layout and function offsets against `abi.expected` using pinned headers. No C graph adapter is linked.

## Build and run

Follow the [checkout setup](../README.md) for Blood 0.0.19, libsndfile and the model. Use Linux x86-64 with Intel NPU access, a C compiler, ar, curl and the Level Zero loader. Tested with intel-npu-driver 1.39.1, level-zero-loader 1.34.0 and graph extension 1.20. The adapter requires graph extension 1.13 or newer within major version 1, single-stage graph initialization and compute queue group zero. The build caches three checksum-pinned headers under .build/ze.

```sh
# Only when preparing or refreshing the local trusted cache
just blood-prepare NPU

just blood-npu
./lulabye-npu file sample.wav --raw
./lulabye-npu file sample.wav --device CTC
```

OpenVINO 2026.5.1 compiles the ONNX model into ctc/NPU.blob. The direct worker maps that file read-only and passes its native prefix to Intel's driver. The footer checks detect format mismatches and cannot authenticate a graph. Use only a cache prepared locally from the pinned model. Regenerate it after an incompatible driver change. The file worker has no microphone, typing, clipboard or fallback path.

## Verify

Build the C++ reference and lulabye-native first. Install the public fixtures with `just blood-fixtures` and have ffmpeg and ALSA sample WAVs available. The score oracle uses the checkout OpenVINO SDK. The loader test uses glibc LD_DEBUG on a separate candidate process.

```sh
just test-blood-npu
just blood-npu-timing
```

The timing recipe runs six measured pairs after warmup for each length and reference. Each invocation starts a new process. Check whole-process time because the stage timer excludes graph setup and teardown.

API references include the [Level Zero core headers](https://github.com/oneapi-src/level-zero/blob/v1.34.0/include/ze_api.h) and [Intel graph extension](https://github.com/intel/level-zero-npu-extensions/blob/017d962e01f49855d612922e092dbbcb77030f8c/ze_graph_ext.h).

## Compile on the device from fixed-shape IR

The package preparation path has two steps. The first uses the full OpenVINO SDK for ONNX import, reshaping and serialization. The second consumes only the resulting XML and weights, verifies their combined digest and invokes Intel's compiler through Level Zero. This removes the OpenVINO core, ONNX frontend and device plugin from the second process. The two Intel compiler libraries still come from the SDK.

```sh
just blood-npu-ir
just blood-npu-compile
.build/npu-ir/lulabye-npu file sample.wav --raw
just test-blood-npu-ir
```

The final recipe rebuilds both stages and uses the original ctc/NPU.blob as the score oracle. Run the [standard tests](#verify) as well. The test environment needs Python 3, glibc, the pinned model and the public fixtures.

The first step writes .build/npu-ir/model.xml and model.bin. To rerun only the device step, retain those files, the checked tokens, vocabulary, worker build prerequisites and the SDK's libopenvino_intel_npu_compiler.so and libopenvino_intel_npu_compiler_loader.so under sdk/runtime/lib/intel64. The device step uses the Arch driver at /usr/lib/libze_intel_npu.so.1. It stages symlinks in a private directory for this one child process. It verifies loaded libraries with LD_DEBUG, disables driver compilation caching and reimports the generated ELF before publishing .build/npu-ir/ctc/NPU.blob. The original ctc/NPU.blob and installed package stay untouched. Never pass untrusted IR to the internal C helper.

The installed driver alone reported native graph support. With the compiler pair available it reported compiler 8.5 and opset 11. The packet matches [Intel's IR example](https://github.com/intel/linux-npu-driver/blob/v1.39.1/validation/umd-test/graph_utilities.hpp) and the loader follows [Intel's compiler lookup](https://github.com/intel/linux-npu-driver/blob/v1.39.1/umd/level_zero_driver/source/ext/vcl_symbols.hpp).

## Measuring graph setup

The worker uses a read-only shared mapping and one allocation for three aligned tensor regions. Always replace the cache by rename. Rewriting a mapped inode can damage an active inference. Set `LULABYE_PROFILE=1` for chunk processing, inference and decoding counters. Use whole-process timings to include device setup and teardown.
