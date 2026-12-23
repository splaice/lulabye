# Blood audio kernels

The [NPU workers](../npu/README.md) combine these kernels with the audio and
decoder code in `native/`. The [overlay](../overlay/render.blood) uses
microphone levels supplied by the recorder.

From the repository root, run `just blood-sdk` and `just test-blood-wav`
for the kernel tests and integer PCM conversion checks. Run `just package`
to build the [installable preview](../README.md#installation).

See the [kernel contracts](../SPEC.md) for the FFT, normalization,
chunking, decoding and WAV input requirements.
