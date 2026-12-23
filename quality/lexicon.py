"""Build the optional sorted word list from an unmodified cmudict 1.1.1 wheel."""

import hashlib
import re
import shutil
import sys
from pathlib import Path


def spellings(source):
    data = (source / "cmudict.dict").read_bytes()
    digest = "81917843c7f44ce2b094ac63873c2c7a4cf802040792c455ba3ca406891c3d22"
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("Unexpected CMUdict digest")
    return set(re.findall(rb"^([a-z']+) ", data, re.MULTILINE))


if __name__ == "__main__":
    source = Path(sys.argv[1])
    dest = Path(sys.argv[2])
    words = spellings(source)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "LICENSE", dest.with_suffix(".LICENSE"))
    dest.write_bytes(b"\n".join(sorted(words)) + b"\n")
