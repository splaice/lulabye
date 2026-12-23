"""Partition a pinned 17-block English FastConformer for an offline NPU trial."""

import hashlib
import sys
import tempfile
from pathlib import Path

import openvino as ov
from openvino.passes import ConstantFolding, Manager

name = sys.argv[1]
folder = Path(".build/quality") / name
pins = {
    "parakeet": {
        "model.onnx": "936806cf3dd0db5aba53f8c7410bb5632d7a8ad6b2c51009f5e4fc0890ec76bf",
        "tokens.txt": "450e56bd2f036fe5b6aa821865838cc5aa9d8b0106134ce9a9ba0664abe6cd10",
    },
    "fastconformer": {
        "model.onnx": "b56bba993b7fdbdc185c9bbe450bbdbfb8a05d3f0a1fae9a0093b274f8c9ceca",
        "tokens.txt": "89c165b98df7af718ec0e872177279bfad4ade51331f1be92753c9583a1ef30d",
    },
}[name]
for filename, digest in pins.items():
    with (folder / filename).open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != digest:
            raise ValueError(filename)

core = ov.Core()
model = core.read_model(folder / "model.onnx")
model.reshape({"audio_signal": [1, 80, 800], "length": [1]})
passes = Manager()
passes.register_pass(ConstantFolding())
passes.run_passes(model)
cut = next(
    n
    for n in model.get_ordered_ops()
    if n.friendly_name == "/layers.7/norm_out/LayerNormalization"
)
if list(cut.get_output_shape(0)) != [1, 100, 512] or list(model.output().shape) != [
    1,
    100,
    1025,
]:
    raise ValueError("Incompatible encoder or CTC shape")
audio, length = model.get_parameters()
hidden = ov.opset13.parameter([1, 100, 512], name="hidden")
cut.output(0).replace(hidden.output(0))
first = ov.Model([cut.output(0)], [audio, length]).clone()
second = ov.Model(model.get_results(), [hidden, length])
# Keep the previous pair intact if either compile or size check fails.
with tempfile.TemporaryDirectory(dir=folder) as tmp:
    for index, graph in enumerate((first, second)):
        print(graph.inputs, graph.outputs, flush=True)
        compiled = core.compile_model(graph, "NPU")
        stream = compiled.export_model()
        data = stream if isinstance(stream, bytes) else stream.getvalue()
        print(index, len(data), flush=True)
        if len(data) > 134217728:
            raise ValueError("Stage exceeds graph budget")
        (Path(tmp) / f"stage{index}.blob").write_bytes(data)
        del compiled, stream, data
    for stage in ("stage0.blob", "stage1.blob"):
        (Path(tmp) / stage).replace(folder / stage)
