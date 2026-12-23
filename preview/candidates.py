"""Build a private pipe protocol into the preview Medium worker only."""

import sys
from pathlib import Path

beam = Path(sys.argv[1]) / "beam.blood"
src = beam.read_text()
for name in ("beam_decode", "beam_rank", "rank_prefixes"):
    start = src.index("fn " + name + "(")
    end = src.index("-> u64 {", start)
    src = src[:end] + src[end:].replace("-> u64 {", "-> u64 needs { Files } {", 1)
for marker, block in [
    (
        "        let base = context_stats(words,original)",
        r"""
        let _ = Files.write(1,"CHUNK|")
        let _ = Files.write(1,original)
        let _ = Files.write(1,"\n")
""",
    ),
    (
        "            if gain > high {",
        r"""
            if stats[0]==base[0] && stats[1]<=base[1] {
                // Signed fixed point with a bias, no formatting allocations.
                if gain < -1000.0 || gain > 1000.0 { return rows+1 }
                let digits: [u8;15]=[0;15]
                let v=((gain+1000.0)*10000000000.0+0.5).to_u64()
                for j in 0..14 {
                    digits[13-j]=(48+v%10).to_u8()
                    v=v/10
                }
                digits[14]=124
                let _ = Files.write(1,digits)
                let _ = Files.write(1,text[0..size])
                let _ = Files.write(1,"\n")
            }
""",
    ),
]:
    if src.count(marker) != 1:
        raise ValueError("Medium decoder changed")
    src = src.replace(marker, block + marker)
beam.write_text(src)

# Use the same import lock as the two larger workers. Leave doctor() alone.
worker = beam.with_name("worker.blood")
src = worker.read_text()
marker = "let request = load_request(blob, size_bytes)"
if src.count(marker) != 2:
    raise ValueError("Medium request layout changed")
worker.write_text(src.replace(marker, "let request = medium_request(blob, size_bytes)", 1))
