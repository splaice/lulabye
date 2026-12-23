"""Fetch exact experimental weights and generate fixed-shape IR outside the release tree."""

import hashlib
import subprocess
import sys
from pathlib import Path

models = {
    "medium": (
        "1ff1f9cf6cc2ec9f7b57c21d8e3d6262be2942ab",
        "0b3f57c704dfb3e94716898f17649aef29939625494f35c59b86c7278db512ff",
        "c6a9ebcdd25bd7a4609ab64e694ce91b7e2503f4a8c77df6daca405b2734df6a",
        "1adce7866285e6a4aac6208b120d5b8e4302b7cae5f2ae541c343097773fd988",
    ),
    "large": (
        "2ddd7c3166bb64cf7ac2911e75e2991bd82fb370",
        "44e0d51556e5d99fdfff481660bef8d5a1dcd3cd1b2f34ec55c2f421a296a66a",
        "7055703cc9c5dc787706d10d4c0260a903695d4958933a97f64352902320c5c5",
        "017c5fd34f8ce72ad8463da7c1a8c625e98a7d9fd70ccef2e2f50afe38406738",
    ),
}
name = sys.argv[1]
if name not in ("medium", "half-medium", "medium-int8", "large-int8"):
    raise SystemExit("Unknown candidate")
model = "large" if name.startswith("large") else "medium"
rev, floating, quantized, tokens = models[model]
url = f"https://huggingface.co/csukuangfj/sherpa-onnx-nemo-ctc-en-conformer-{model}/resolve/{rev}/"
base = Path(".build/quality").resolve()
folder = base / model
folder.mkdir(parents=True, exist_ok=True)


def fetch(file, digest):
    path = folder / file
    if not path.exists():
        subprocess.run(
            ["curl", "-fsSL", "--retry", "2", url + file, "-o", path], check=True
        )
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise SystemExit("Bad model digest for " + file)
    return path


fetch("tokens.txt", tokens)
source = (
    fetch("model.int8.onnx", quantized)
    if name.endswith("int8")
    else fetch("model.onnx", floating)
)
work = base / name
(work / ".build/npu-ir").mkdir(parents=True, exist_ok=True)
(work / "ctc").mkdir(exist_ok=True)
link = work / "ctc/model.onnx"
if not link.exists():
    link.symlink_to(source)
if not link.samefile(source):
    raise SystemExit("Unexpected candidate link")
args = [Path(".build/npu-ir/export").resolve()]
if name == "half-medium":
    args.append("--fp16")
subprocess.run(args, cwd=work, check=True)
