"""Compile an experimental graph in its own directory, always checking the IR."""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from npu.compile import compile_graph

pins = {
    "medium": "8168be005f18a94b474e518a0b9142d2586e09da569fa218b07ff5e5ada5a827",
    "half-medium": "c044bede9113fdc56e95494084a8b5cf80f0c82abcd23f1def76880fc461db89",
    "medium-int8": "6c928a287ebe568d1f52b0b34033f1bd4c085b5d9ad46025a344723f6f16f5a0",
    "large-int8": "ebfcb3e5d6554554d35f063eaa08a17a6ea0a7a4eb651b25ff9273926b31cd4d",
}
name = sys.argv[1]
digest = pins[name]
base = Path(".build/quality").resolve()
out = base / name / ".build/npu-ir"
shutil.copy2(".build/npu-ir/compile", out / "compile")
compile_graph(
    out,
    digest,
    base / ("large" if name.startswith("large") else "medium") / "tokens.txt",
)
