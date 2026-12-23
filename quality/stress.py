"""Reproducible stationary-noise probes. No recordings or network required."""
import hashlib
import json
import random
import sys
import wave
from array import array
from math import pi, sin

from score import base, fixture, measure, report


def mix(r, kind):
    path = fixture(r)
    with wave.open(str(path)) as w:
        assert (w.getnchannels(),w.getframerate(),w.getsampwidth()) == (1,16000,2)
        signal = array('h', w.readframes(w.getnframes()))
    rng = random.Random(r['id'])
    if kind == 'hiss':
        noise = [rng.gauss(0,1) for _ in signal]
    else:
        noise = [sin(2*pi*120*i/16000)+.5*sin(2*pi*240*i/16000)+.2*rng.gauss(0,1)
                 for i in range(len(signal))]
    # 10 dB whole-file SNR. Scale both inputs together to avoid clipping.
    gain = (sum(x*x for x in signal)/(10*sum(x*x for x in noise)))**.5
    samples = [x+gain*y for x,y in zip(signal,noise,strict=True)]
    scale = min(1,32767/max(map(abs,samples)))
    name = kind+'-'+r['id']
    dest = base/'audio'/(name+'.wav')
    with wave.open(str(dest),'wb') as w:
        w.setparams((1,2,16000,0,'NONE',''))
        w.writeframes(array('h',(round(x*scale) for x in samples)).tobytes())
    return {**r,'id':name,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'noise':kind}


def run(tag, worker, split):
    manifest = base/(split+'manifest.json')
    rows = json.loads(manifest.read_text())
    if split.endswith('stress-'):
        for r in rows:
            r.update(measure(r,worker))
        for kind in ['hiss','hum']:
            print(kind)
            report([r for r in rows if r['noise']==kind])
    else:
        for r in rows:
            r.update(measure(r,worker))
    report(rows)
    (base/(split+tag+'.json')).write_text(json.dumps(rows,indent=2))


if __name__ == '__main__':
    if sys.argv[1]=='mix':
        for prefix in ('','validation-'):
            rows=json.loads((base/(prefix+'manifest.json')).read_text())
            samples=[mix(r,k) for r in rows[:40] for k in ('hum','hiss')]
            (base/(prefix+'stress-manifest.json')).write_text(json.dumps(samples,indent=2))
    else:
        run(*sys.argv[1:])
