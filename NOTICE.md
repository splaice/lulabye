# Third-party notices

The [MIT License](LICENSE) applies to original LulaBye code. Third-party material retains its own terms.

## Binary distribution

The capture overlay embeds the Latin WOFF2 subsets of [Fraunces](https://github.com/undercasetype/Fraunces) and [Manrope](https://github.com/googlefonts/manrope) from Google Fonts under the [SIL Open Font License 1.1](overlay/FONT-LICENSE.txt). The license accompanies the binaries as `FONT-LICENSE.txt`.

The public pacman package uses the same runtime and preparation tools as the release archive. The archive includes the [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28) license, third-party notices and Unicode license in `runtime/licenses/`. The build checks ABI layouts against MIT-licensed [Level Zero](https://github.com/oneapi-src/level-zero) and [NPU extension](https://github.com/intel/level-zero-npu-extensions) headers. The headers, system libraries, drivers, SDK, model files, compiled graphs and dictionaries are excluded from the binary download.

## Local preparation

Review the upstream terms for your intended use. Setup obtains the following separately.

- [Intel OpenVINO](https://github.com/openvinotoolkit/openvino) and [GenAI](https://github.com/openvinotoolkit/openvino.genai) for graph preparation.
- [CMUdict](https://pypi.org/project/cmudict/1.1.1/) and [SymSpellPy](https://pypi.org/project/symspellpy/6.9.0/) for context scoring. The installer retains dictionary notices beside the generated table.
- NVIDIA speech model conversions hosted by csukuangfj for [FastConformer](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-fast-conformer-ctc-en-24500), [Parakeet](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000) and [Conformer Medium](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-ctc-en-conformer-medium). Review the model cards and applicable [NVIDIA terms](https://ngc.nvidia.com/legal/terms).
- [Google ELECTRA Small](https://huggingface.co/google/electra-small-discriminator) for rescoring.

The project grants no redistribution rights for these downloads or their derivatives. Keep the prepared installation and any local Arch packages containing these assets private. The public package built by `packaging/arch/public/build` excludes them.

## Evaluation data

The following excerpts are licensed under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). We selected, capitalized and punctuated the reference transcripts for evaluation. They are excluded from the binary distribution.

- [quality/punctuation.txt](quality/punctuation.txt) uses [LibriSpeech](https://www.openslr.org/12/) by Vassil Panayotov, Guoguo Chen, Daniel Povey and Sanjeev Khudanpur, based on LibriVox readings.
- [quality/requests.txt](quality/requests.txt) uses [MINDS-14](https://huggingface.co/datasets/PolyAI/minds14) by Daniela Gerz, Pei-Hao Su, Razvan Kusztos, Avishek Mondal, Michal Lis, Eshan Singhal, Nikola Mrksic, Tsung-Hsien Wen and Ivan Vulic.
- [quality/evidence](quality/evidence) uses [ASR Technical Sentences](https://huggingface.co/datasets/danielrosehill/ASR-Technical-Sentences) by Daniel Rosehill, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Audio is regenerated locally from the pinned public source and is excluded from the binary distribution.
- The VAD research prototype in [quality/vad.py](quality/vad.py) evaluates [Silero VAD](https://github.com/snakers4/silero-vad) (MIT) from a pinned public model source. The model is downloaded under `.build/` for local evaluation and is not shipped in the binary distribution.

Silero VAD MIT License

Copyright (c) 2020-present Silero Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
