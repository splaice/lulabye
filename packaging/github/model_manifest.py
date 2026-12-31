"""Write and verify SHA-256 manifests for prepared model assets."""
import hashlib
import sys
from pathlib import Path


def assets(runtime):
    return sorted(
        path
        for path in runtime.rglob("*")
        if path.is_file()
        and (
            path.suffix == ".blob"
            or path.name in {"tokens.txt", "vocab.txt", "context"}
        )
    )


def write_manifest(runtime):
    runtime = Path(runtime)
    lines = []
    for path in assets(runtime):
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        lines.append(f"{digest}  {path.relative_to(runtime)}")
    if not lines:
        raise SystemExit(f"No model assets found under {runtime}")
    (runtime / "models.sha256").write_text("\n".join(lines) + "\n")
    return len(lines)


def verify_manifest(runtime):
    runtime = Path(runtime)
    manifest = runtime / "models.sha256"
    if not manifest.is_file():
        raise SystemExit(f"Missing {manifest}")
    for line in manifest.read_text().splitlines():
        digest, relative = line.split("  ", 1)
        path = runtime / relative
        if not path.is_file():
            raise SystemExit(f"Missing asset {relative}")
        with path.open("rb") as handle:
            actual = hashlib.file_digest(handle, "sha256").hexdigest()
        if actual != digest:
            raise SystemExit(f"Digest mismatch for {relative}")
    return len(manifest.read_text().splitlines())


if __name__ == "__main__":
    action, runtime = sys.argv[1], sys.argv[2]
    count = write_manifest(runtime) if action == "write" else verify_manifest(runtime)
    print(f"{action}: {count} model asset(s) verified" if action == "verify"
          else f"{action}: {count} model asset(s)")
