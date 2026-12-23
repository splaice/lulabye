"""Compile the two pinned IR files into a private, validated worker cache."""
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]


def compile_graph(out, digest, tokens):
    cache = out / "ctc"
    cache.mkdir(parents=True, exist_ok=True)
    with (out / "prepare.lock").open("a") as lock, tempfile.TemporaryDirectory(dir=out) as tmp:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("NPU cache preparation already running")
        stage = Path(tmp)
        # Intel's driver locates the compiler loader beside its own library.
        # Only this child process sees the staged SDK compiler pair.
        driver = Path("/usr/lib/libze_intel_npu.so.1")
        (stage / driver.name).symlink_to(driver.resolve(strict=True))
        for suffix in ("", "_loader"):
            lib = root / f"sdk/runtime/lib/intel64/libopenvino_intel_npu_compiler{suffix}.so"
            (stage / lib.name).symlink_to(lib.resolve(strict=True))
        packet = bytearray(struct.pack("<I", 2))
        for ext in ("xml", "bin"):
            data = (out / f"model.{ext}").read_bytes()
            packet.extend(struct.pack("<Q", len(data)))
            packet.extend(data)
        if hashlib.sha256(packet).hexdigest() != digest:
            raise SystemExit("Unexpected IR. Recreate it with the pinned SDK and model.")
        del data
        (stage / "ctc").mkdir()
        blob = stage / "ctc/NPU.blob"
        with blob.open("wb") as dest:
            proc = subprocess.run([out / "compile"], input=packet, stdout=dest, stderr=subprocess.PIPE,
                                  env=dict(os.environ, LD_LIBRARY_PATH=tmp, LD_DEBUG="libs"), timeout=180)
        del packet
        loaded = [line.split(b"calling init: ")[-1].strip().split(b"/")[-1]
                  for line in proc.stderr.splitlines() if b"calling init: " in line]
        libs = {lib for lib in loaded if b"openvino" in lib}
        if proc.returncode or libs != {b"libopenvino_intel_npu_compiler_loader.so",
                                       b"libopenvino_intel_npu_compiler.so"}:
            print("\n".join(line for line in proc.stderr.decode(errors="replace").splitlines()
                            if not line.strip().split(":")[0].isdigit())[-2000:])
            raise SystemExit(f"IR compilation or dependency check failed ({proc.returncode}, {libs})")
        files = ("ctc/tokens.txt", "vocabulary.toml", "lulabye-npu", "lulabye-desktop")
        for path in files:
            shutil.copy2(tokens if path == "ctc/tokens.txt" else root / path, stage / path)
        # Import in a separate process with the real deployment ABI, without the compiler.
        subprocess.run([stage / "lulabye-desktop", "doctor"], check=True, timeout=30)
        for path in files:
            (stage / path).replace(out / path)
        blob.replace(cache / blob.name)
        print("Reimported native graph. Only the two Intel compiler libraries loaded from OpenVINO.")


if __name__ == "__main__":
    compile_graph(root / ".build/npu-ir",
                  "8168be005f18a94b474e518a0b9142d2586e09da569fa218b07ff5e5ada5a827",
                  root / "ctc/tokens.txt")
