"""Run npu/test_scores.sh first to build the direct Level Zero test harness."""

import subprocess
from pathlib import Path

import numpy as np
import openvino as ov


def check(path, first):
    actual = subprocess.check_output(
        [".build/blood-scores/compare", path, "encoder" if first else "decoder"],
        timeout=60,
    )
    model = ov.Core().import_model(path.read_bytes(), "NPU")
    request = model.create_infer_request()
    shape = (1, 80, 800) if first else (1, 100, 512)
    expected = bytearray()
    for frames in (800, 2, 25, 31, 32, 33, 159, 160, 161, 799, 800):
        x = ((np.arange(np.prod(shape)) + frames) % 97 - 48).astype(np.float32) / 32
        y = request.infer([x.reshape(shape), np.array([frames], dtype=np.int64)])[0]
        valid = y if first else y[:, : (frames + 7) // 8]
        if not np.isfinite(valid).all():
            raise ValueError("Nonfinite scores")
        expected.extend(valid.tobytes())
    if expected != actual:
        raise ValueError(f"Stage mismatch {path}")
    print(path, len(actual) // 4, "values matched bit for bit")


for name in ("parakeet", "fastconformer"):
    folder = Path(".build/quality") / name
    check(folder / "stage0.blob", True)
    check(folder / "stage1.blob", False)
