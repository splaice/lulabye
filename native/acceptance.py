"""Public FSDD and synthesized speech. Never print audio or transcripts."""
import ctypes as c
import io
import os
from pathlib import Path
import random
import struct
import subprocess as sp
import sys
from candidate import select_worker
import tempfile
import wave
import zipfile

root = Path(__file__).resolve().parents[1]
build = root / ".build"
device = sys.argv[1]
candidate = select_worker(device, sys.argv[2:])
assert device == "CTC"
env = dict(os.environ, LULABYE_CONFIG=str(root / "vocabulary.toml"))
env.pop("LULABYE_CHECK_BUDGET", None)
if device == "CTC":
    env["LULABYE_CHECK_BUDGET"] = "1"


def resample(data, rate):
    return sp.run(["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", str(rate),
                   "-i", "-", "-ar", "16000", "-f", "s16le", "-"],
                  input=data, stdout=sp.PIPE, check=True).stdout


def voices():
    with zipfile.ZipFile(build / "digits.zip") as z:
        assert z.comment == b"26eb9aaf76e81b692f806f9140c2d2777410d7a1"
        files = {Path(f).name: f for f in z.namelist() if f.endswith("_0.wav")}
        speakers = sorted({f.split("_")[1] for f in files})
        assert len(speakers) == 6
        for speaker in speakers:
            data = bytearray()
            for i in range(10):
                with wave.open(io.BytesIO(z.read(files[f"{i}_{speaker}_0.wav"]))) as w:
                    assert w.getparams()[:3] == (1, 2, 8000)
                    data.extend(w.readframes(w.getnframes()) + bytes(1600))
            yield resample(data, 8000)
    folder = build / "speech-tools/espeakng_loader"
    lib = c.CDLL(str(folder / "libespeak-ng.so"))
    rate = lib.espeak_Initialize(2, 0, os.fsencode(folder), 0)
    assert rate > 0
    data = bytearray()

    @c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
    def collect(ptr, size, events):
        if ptr and size:
            data.extend(c.string_at(ptr, size*2))
        return 0

    lib.espeak_SetSynthCallback(collect)
    for voice in (b"English (America)", b"English (Great Britain)", b"English (Scotland)", b"English (Caribbean)", b"English (Lancaster)"):
        assert lib.espeak_SetVoiceByName(voice) == 0, voice
        data.clear()
        phrase = b"Please move the meeting to Friday at four thirty. What time is the train?"
        assert lib.espeak_Synth(phrase, len(phrase)+1, 0, 1, 0, 1, None, None) == 0
        assert data
        yield resample(data, rate)


def verify(path, case, valid):
    for flags in ([], ["--raw"]):
        pair = [sp.run([root / app, "file", path, "--device", device, *flags],
                       env=env, capture_output=True, timeout=30)
                for app in ("lulabye", candidate)]
        if any(p.returncode != int(not valid) or bool(p.stdout.strip()) != valid
               for p in pair) or pair[0].stdout != pair[1].stdout:
            raise RuntimeError((case, flags, [(p.returncode, len(p.stdout)) for p in pair]))


with tempfile.TemporaryDirectory() as temp:
    clip = Path(temp) / "test.wav"

    def check(data, case, valid=True):
        with wave.open(str(clip), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(data)
        verify(clip, case, valid)

    speech = list(voices())
    print(len(speech), "speaker sequences ready", flush=True)
    for i, samples in enumerate(speech):
        check(samples, i)
    rng = random.Random(15)
    for i in (0, 6, 8):
        noisy = b"".join(struct.pack("<h", max(-32768, min(32767, v + rng.randint(-256, 256))))
                         for v, in struct.iter_unpack("<h", speech[i]))
        check(noisy, f"noise-{i}")
    check((b"".join(speech)*6)[:3840000], "two minutes")
    check(bytes(32000), "silence", False)
    check(speech[0][:7998], "short", False)
    check(bytes(3840002), "too long", False)
    for invalid in (b"", b"RIFF", b"RIFF\xff\xff\xff\xffWAVEfmt "):
        clip.write_bytes(invalid)
        verify(clip, "malformed", False)
    print(device, "15 speech cases and 6 rejection cases matched in both modes")
