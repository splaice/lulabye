"""Measure hold marker removal to the last byte received by a private terminal."""
from pathlib import Path
from statistics import median
import os
import subprocess as sp
import time


def benchmark(root, d, env, wait_for, run):
    env["XDG_CACHE_HOME"] = str(d / "cache")
    workers = [Path(os.environ.get("LULABYE_TEST_REFERENCE", "/usr/bin/lulabye")),
               Path(os.environ.get("LULABYE_TEST_CANDIDATE", root / "lulabye-desktop"))]
    # A real wtype process delivers a public phrase to a raw PTY in headless Sway.
    # Timestamp the read in the receiver, independently of worker exit and polling.
    reader = d / "timed-reader"
    reader.write_text("""#!/usr/bin/python3
from pathlib import Path
import os, time, tty
tty.setraw(0)
Path("listening").touch()
while True:
    chunk = os.read(0, 4096)
    end = time.monotonic_ns()
    if not chunk:
        break
    if not Path("data").exists():
        Path("first").write_text(str(end))
    with open("data", "ab") as out:
        out.write(chunk)
    Path("stamp.tmp").write_text(f"{end} {Path('data').stat().st_size}")
    Path("stamp.tmp").replace("stamp")
""")
    reader.chmod(0o700)
    recorder = d / "pw-record"
    recorder.write_text("#!/bin/sh\ncat fixture || exit 1\ntouch started\nexec sleep 10\n")
    recorder.chmod(0o700)
    env["PATH"] = str(d) + ":/usr/bin"
    with sp.Popen(["foot", "-c", "/dev/null", reader], env=env, cwd=d,
                  stdout=sp.DEVNULL) as terminal:
        try:
            wait_for(d / "listening")
            for seconds in (1.5, 3, 7):
                run("ffmpeg", "-loglevel", "error", "-y", "-stream_loop", "-1",
                    "-i", "speech.wav", "-t", str(seconds), "clip.wav")
                run("ffmpeg", "-loglevel", "error", "-y", "-i", "clip.wav",
                    "-f", "f32le", "fixture")
                outputs = [run(worker, "file", "clip.wav").rstrip(b"\n") for worker in workers]
                assert all(outputs)
                if not os.environ.get("LULABYE_COMPARE_MODELS"):
                    assert outputs[0] == outputs[1]
                print("Expected byte counts", list(map(len, outputs)), flush=True)
                times = [[], []]
                first = [[], []]
                for trial in range(7):
                    for index in ([1, 0] if trial % 2 else [0, 1]):
                        expected = outputs[index]
                        for path in ("started", "data", "stamp"):
                            (d / path).unlink(missing_ok=True)
                        held = d / "lulabye.held"
                        held.touch()
                        with sp.Popen([workers[index], "hold", "--type"], cwd=d, env=env,
                                      stdout=sp.PIPE, stderr=sp.PIPE) as worker:
                            try:
                                wait_for(d / "started")
                                if os.getenv("LULABYE_CANDIDATE_TIMING"):
                                    time.sleep(.35)  # Allow the first graph to load during capture.
                                start = time.monotonic_ns()
                                held.unlink()
                                out, err = worker.communicate(timeout=10)
                                assert not worker.returncode and not out, err[-300:]
                            finally:
                                held.unlink(missing_ok=True)
                                if worker.poll() is None:
                                    worker.kill()
                        wait_for(d / "stamp")
                        for _ in range(100):
                            stamp, size = map(int, (d / "stamp").read_text().split())
                            if size == len(expected) and (d / "data").read_bytes() == expected:
                                break
                            time.sleep(.01)
                        else:
                            raise AssertionError("Unexpected typed text")
                        assert stamp >= start
                        if trial:
                            first[index].append((int((d/"first").read_text()) - start) / 1e6)
                            times[index].append((stamp - start) / 1e6)
                old, new = map(median, times)
                print(f"First byte {seconds}s reference {median(first[0]):.1f} ms, direct {median(first[1]):.1f} ms", flush=True)
                print(f"{seconds}s release to text over six pairs, reference {old:.1f} ms, "
                      f"direct {new:.1f} ms ({new/old-1:+.1%})", flush=True)
        finally:
            terminal.terminate()
