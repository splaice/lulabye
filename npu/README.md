# Direct Intel NPU inference

The Blood file worker shares the desktop inference code and reuses the existing audio reader, feature extraction, chunk loop, decoder and formatter. Blood checks the cache envelope and owns the request lifetime. Blood in `level_zero.blood` uses `@indirect` inside the unsafe boundary to call the Intel graph extension through its function table, validates the device tensors and submits a reusable synchronous command list. At build time `abi.c` checks layout and function offsets against `abi.expected` using pinned headers. No C graph adapter is linked.

## Build and run

From the repository root, run `just workers` to build the Blood workers.
The build checks the Level Zero ABI against pinned headers before compiling.
The [installer](../packaging/github/install.sh) uses OpenVINO to compile
the graphs for the local driver. The installed workers load them directly
with Level Zero. See [installation](../README.md#installation).

## Measuring graph setup

The worker uses a read-only shared mapping and one allocation for three aligned tensor regions. Always replace the cache by rename. Rewriting a mapped inode can damage an active inference. Set `LULABYE_PROFILE=1` for chunk processing, inference and decoding counters. Use whole-process timings to include device setup and teardown.
