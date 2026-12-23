"""Compare the packaged NPU logits to every saved public ELECTRA score."""

import json
import subprocess
import sys
from pathlib import Path

from score import base

runtime = Path(sys.argv[1]).resolve().parent
sys.path.insert(0, str(runtime))
from electra_runtime import infer

count = 0
for prefix in (
    "",
    "validation-",
    "extra-",
    "validation-extra-",
    "fresh-",
    "validation-fresh-",
):
    saved = json.loads((base / "electra" / (prefix + "scores.json")).read_text())
    data = infer(list(saved))
    assert list(saved.values()) == json.loads(json.dumps(data))
    count += len(saved)
print("Identical candidate scores", count)
for invalid in (bytes(1535), bytes([255]) * 1536):
    result = subprocess.run(
        [runtime / "electra/infer", runtime / "electra/model.blob"],
        input=invalid,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode and not result.stdout
