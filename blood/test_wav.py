"""Compare exact sample conversion and malformed RIFF handling."""
import ctypes as c
import io
import random
import struct
import wave

import sys

wav = c.CDLL(sys.argv[1] if len(sys.argv) > 1 else "./.build/blood/wav.so").lb_wav
wav.argtypes = [c.c_char_p, c.c_size_t, c.POINTER(c.c_float), c.c_size_t]
wav.restype = c.c_uint64
rng = random.Random(32)
for width in range(1, 5):
    raw = rng.randbytes(65536 * width)
    stream = io.BytesIO()
    with wave.open(stream, "wb") as fp:
        fp.setparams((1, width, 16000, 0, "NONE", ""))
        fp.writeframes(raw)
    src = stream.getvalue()
    out = (c.c_float * 65536)()
    assert wav(src, len(src), out, len(out)) == len(out)
    for i, actual in enumerate(out):
        val = int.from_bytes(raw[i*width:(i+1)*width], "little", signed=width > 1)
        if width == 1:
            val -= 128
        assert actual == c.c_float(val / (1 << (8*width - 1))).value
    for pos in (20, 22, 24, 28, 32, 34, 40):
        bad = src[:pos] + bytes([src[pos] ^ 1]) + src[pos+1:]
        assert wav(bad, len(bad), out, len(out)) == 0
    for chunk in (src[12:36], src[36:], b"data" + struct.pack("<I", 0)):
        bad = src + chunk
        bad = bad[:4] + struct.pack("<I", len(bad)-8) + bad[8:]
        assert wav(bad, len(bad), out, len(out)) == 0
print("262144 PCM values matched. Malformed formats and duplicate chunks rejected.")
