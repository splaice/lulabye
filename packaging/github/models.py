"""Download pinned upstream inputs and compile the seven graphs for this NPU."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys

import onnx
import openvino as ov
from onnx import TensorProto, helper

from model_manifest import write_manifest

tools = Path(__file__).resolve().parent
runtime = Path(sys.argv[1]).resolve()
base = Path(".build/quality")
models = {
    "fastconformer": (
        "csukuangfj/sherpa-onnx-nemo-fast-conformer-ctc-en-24500",
        "0c9921d70fbaab6b508023c624197f3924e2b49a",
        "model.onnx", "b56bba993b7fdbdc185c9bbe450bbdbfb8a05d3f0a1fae9a0093b274f8c9ceca",
        "tokens.txt", "89c165b98df7af718ec0e872177279bfad4ade51331f1be92753c9583a1ef30d",
    ),
    "parakeet": (
        "csukuangfj/sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000",
        "3af92f152d32c836acabf38f4c993bc96b80eb2d",
        "model.onnx", "936806cf3dd0db5aba53f8c7410bb5632d7a8ad6b2c51009f5e4fc0890ec76bf",
        "tokens.txt", "450e56bd2f036fe5b6aa821865838cc5aa9d8b0106134ce9a9ba0664abe6cd10",
    ),
    "medium": (
        "csukuangfj/sherpa-onnx-nemo-ctc-en-conformer-medium",
        "1ff1f9cf6cc2ec9f7b57c21d8e3d6262be2942ab",
        "model.onnx", "0b3f57c704dfb3e94716898f17649aef29939625494f35c59b86c7278db512ff",
        "tokens.txt", "1adce7866285e6a4aac6208b120d5b8e4302b7cae5f2ae541c343097773fd988",
    ),
    "electra": (
        "google/electra-small-discriminator",
        "fa8239aadc095e9164941d05878b98afe9b953c3",
        "flax_model.msgpack", "732fbc87c683a6d2430ee2060068c2eba2b2ee286dabd8acc5921d192f055970",
        "vocab.txt", "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
    ),
}


def fetch(url, path, digest):
    if not path.exists():
        tmp = path.with_suffix(".partial")
        subprocess.run([
            "curl", "-q", "-fsSL", "--proto", "=https", "--retry", "3", "--retry-all-errors",
            "--connect-timeout", "30", url, "-o", tmp,
        ], check=True)
        tmp.replace(path)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise SystemExit(f"SHA-256 mismatch for {path}")


core = ov.Core()
if "NPU" not in core.available_devices:
    raise SystemExit("No NPU detected. Check intel-npu-driver and /dev/accel access.")
for name, (repo, rev, weights, sha, vocab, vocab_sha) in models.items():
    folder = base / name
    folder.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/{repo}/resolve/{rev}/"
    print(f"Preparing {name} from {repo}", flush=True)
    fetch(url + vocab, folder / vocab, vocab_sha)
    fetch(url + weights, folder / weights, sha)
    target = runtime / name
    if name == "medium":
        target /= "ctc"
        target.mkdir(exist_ok=True)
        model = core.read_model(folder / weights)
        model.reshape({"audio_signal": [1, 80, 800], "length": [1]})
        compiled = core.compile_model(model, "NPU")
        stream = compiled.export_model()
        (folder / "NPU.blob").write_bytes(
            stream if isinstance(stream, bytes) else stream.getvalue()
        )
        del compiled, model, stream
        graphs = ["NPU.blob"]
    elif name == "electra":
        subprocess.run([sys.executable, tools / "electra_graph.py"], check=True)
        graphs = ["model.blob"]
    else:
        subprocess.run([sys.executable, tools / "acoustic_graph.py", name], check=True)
        graphs = ["stage0.blob", "stage1.blob"]
    for graph in graphs:
        if not 200 <= (folder / graph).stat().st_size <= 134217728:
            raise SystemExit(f"Unsupported graph size for {name}/{graph}")
        shutil.copyfile(folder / graph, target / graph)
    shutil.copyfile(folder / vocab, target / vocab)

SILERO_REV = "446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4"
SILERO_SHA = "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"
SILERO_URL = (
    "https://raw.githubusercontent.com/snakers4/silero-vad/"
    f"{SILERO_REV}/src/silero_vad/data/silero_vad.onnx"
)
folder = base / "vad"
folder.mkdir(parents=True, exist_ok=True)
print("Preparing vad from silero-vad", flush=True)
fetch(SILERO_URL, folder / "silero_vad.onnx", SILERO_SHA)
source = onnx.load(folder / "silero_vad.onnx")
if_node = next(node for node in source.graph.node if node.op_type == "If")
branch = next(attr.g for attr in if_node.attribute if attr.name == "then_branch")
nodes = []
for node in branch.node:
    copy = onnx.NodeProto()
    copy.CopyFrom(node)
    for index, output in enumerate(copy.output):
        if output == "16k/output":
            copy.output[index] = "output"
        elif output == "16k/stateN":
            copy.output[index] = "stateN"
    nodes.append(copy)
graph = helper.make_graph(
    nodes,
    "silero_vad_16k",
    [
        helper.make_tensor_value_info("input", TensorProto.FLOAT, ["batch", "n"]),
        helper.make_tensor_value_info("state", TensorProto.FLOAT, [2, "batch", 128]),
    ],
    [
        helper.make_tensor_value_info("output", TensorProto.FLOAT, ["batch", 1]),
        helper.make_tensor_value_info("stateN", TensorProto.FLOAT, [2, "batch", 128]),
    ],
    initializer=list(branch.initializer),
    value_info=list(branch.value_info),
)
extracted = helper.make_model(
    graph,
    opset_imports=list(source.opset_import),
    producer_name="lulabye-vad",
)
extracted.ir_version = source.ir_version
onnx.checker.check_model(extracted)
onnx.save(extracted, folder / "silero_vad_16k.onnx")
model = core.read_model(folder / "silero_vad_16k.onnx")
model.reshape({"input": [1, 576], "state": [2, 1, 128]})
compiled = core.compile_model(model, "NPU")
stream = compiled.export_model()
data = stream if isinstance(stream, bytes) else stream.getvalue()
if not 200 <= len(data) <= 134217728:
    raise SystemExit("Unsupported graph size for vad/model.blob")
(folder / "model.blob").write_bytes(data)
target = runtime / "vad"
target.mkdir(exist_ok=True)
shutil.copyfile(folder / "model.blob", target / "model.blob")
write_manifest(runtime)
