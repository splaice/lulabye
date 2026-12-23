"""Compare every ALSA speaker fixture independently, including chunk boundaries."""
from pathlib import Path
import os
import subprocess as sp
import sys
from candidate import select_worker
import tempfile

root = Path(__file__).resolve().parents[1]
env = dict(os.environ, LULABYE_CONFIG=str(root / "vocabulary.toml"))
env.pop("DBUS_SESSION_BUS_ADDRESS", None)
device = sys.argv[1]
candidate = select_worker(device, sys.argv[2:])
if device != "CTC":
    raise SystemExit("Choose CTC")
if device == "CTC":
    env["LULABYE_CHECK_BUDGET"] = "1"
else:
    env.pop("LULABYE_CHECK_BUDGET", None)
with tempfile.TemporaryDirectory() as d:
    clip = Path(d) / "sample.wav"
    sources = sorted(Path("/usr/share/sounds/alsa").glob("*_*.wav"))
    assert len(sources) >= 8
    cases = [(source, []) for source in sources]
    for frames in (127999, 128000, 128001):
        cases.append((sources[0], ["-af", f"aresample=16000,apad,atrim=end_sample={frames}"]))
        cases.append((sources[0], ["-af", f"aresample=16000,aloop=loop=-1:size=21600,atrim=end_sample={frames}"]))
    for source, filters in cases:
        sp.run(["ffmpeg", "-loglevel", "error", "-y", "-i", source, *filters,
                "-ar", "16000", "-ac", "1", clip], check=True)
        for extra in ([], ["--raw"]):
            ref, actual = [sp.run([root / binary, "file", clip, "--device", device, *extra],
                                     env=env, capture_output=True, timeout=20)
                              for binary in ("lulabye", candidate)]
            if ref.returncode or not ref.stdout.strip() or actual.returncode or ref.stdout != actual.stdout:
                raise SystemExit(f"Mismatch on {source.name} {filters} {extra} ({ref.returncode}, {actual.returncode})")
    print(f"{device} matched {len(cases)} clips in both raw and formatted modes")
