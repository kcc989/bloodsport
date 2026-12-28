"""Render three routes and synchronized stereo mixes into one offline player."""
import argparse
import array
import base64
import ctypes as c
import io
import json
import math
from pathlib import Path
from random import Random
import sys
from time import perf_counter
import wave

here = Path(__file__).resolve().parent
root = here.parents[1]


def wav_bytes(samples, channels):
    if sys.byteorder != "little":
        samples.byteswap()
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setparams((channels, 2, 48000, 0, "NONE", ""))
        f.writeframes(samples.tobytes())
    return data.getvalue()


def gravel():
    # Irregular broadband contacts generated locally.
    rng = Random(811)
    samples = array.array("h", [0]) * (48000*8)
    at = 3600
    while at < len(samples):
        last = 0
        for j in range(min(10000, len(samples)-at)):
            last = 0.85*last + rng.uniform(-1,1)
            envelope = math.exp(-j/1750) * min(1,j/90)
            samples[at+j] = int(max(-30000,min(30000,11000*last*envelope)))
        at += rng.randint(17400,24700)
    return wav_bytes(samples,1)


def renderer(library):
    render = c.CDLL(str(library)).bs_walk
    render.restype = c.c_uint64
    render.argtypes = [c.c_char_p,c.c_size_t,c.POINTER(c.c_float),c.c_size_t,c.c_uint32,
                       c.POINTER(c.c_float),c.c_size_t,c.POINTER(c.c_float),c.c_size_t]
    return render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="short WAV, defaults to generated gravel contacts")
    parser.add_argument("--output", type=Path, default=root / "target/soundwalk.html")
    parser.add_argument("--start", type=float, nargs=2, default=[2,4], metavar=("X","Z"))
    parser.add_argument("--goal", type=float, nargs=2, default=[14,4], metavar=("X","Z"))
    parser.add_argument("--listener", type=float, nargs=2, default=[5,6], metavar=("X","Z"))
    parser.add_argument("--cost", type=float, default=8)
    parser.add_argument("--echo", type=float, default=0.16)
    args = parser.parse_args()
    if not 1 <= args.cost <= 10000 or not 0 <= args.echo <= 1:
        parser.error("cost must be 1–10000 and echo 0–1")
    for x,z in (args.start,args.goal,args.listener):
        if not 0 <= x <= 16 or not 0 <= z <= 12:
            parser.error("points must fit within the 16 by 12 courtyard")
    if args.output.suffix.lower() != ".html" or args.output.resolve() == (here/"player.html").resolve():
        parser.error("choose a separate HTML output file")
    if args.input and (args.input.stat().st_size > 8388608 or args.output.resolve() == args.input.resolve()):
        parser.error("use a distinct WAV input of at most 8 MiB")
    data = args.input.read_bytes() if args.input else gravel()
    library = root / "target/soundwalk.so"
    if not library.exists():
        parser.error("run examples/soundwalk/build.sh first")
    render = renderer(library)
    cfg = (c.c_float*8)(*args.start,*args.goal,*args.listener,args.cost,args.echo)
    meta = (c.c_float*65)()
    pcm = (c.c_float*(2*2880000))()
    scenes = []
    for mode,name in enumerate(("Direct", "Costly surface", "Barrier")):
        start = perf_counter()
        n = render(data,len(data),cfg,len(cfg),mode,meta,len(meta),pcm,len(pcm))
        if not n:
            parser.error(f"{name} failed. Check the WAV and choose distinct reachable floor points")
        points = [meta[1+2*i:3+2*i] for i in range(int(meta[0]))]
        length = sum(math.dist(a,b) for a,b in zip(points,points[1:]))
        print(f"{name}  {n} frames  {length:.2f} m  {1000*(perf_counter()-start):.2f} ms in Blood")
        samples = array.array("h",(round(pcm[i]*32767) for i in range(2*n)))
        audio = base64.b64encode(wav_bytes(samples,2)).decode("ascii")
        scenes.append(dict(name=name,points=points,length=length,wav=audio))
    dry = c.CDLL(str(library)).bs_dry
    dry.restype = c.c_uint64
    dry.argtypes = [c.c_char_p,c.c_size_t,c.POINTER(c.c_float),c.c_size_t]
    if dry(data,len(data),pcm,len(pcm)) != n:
        parser.error("Could not prepare dry stereo clip")
    model = dict(processor=(here/"processor.js").read_text(),scenes=scenes,listener=args.listener,cost=args.cost,echo=args.echo,
                 dry=base64.b64encode(c.string_at(pcm,n*8)).decode("ascii"),
                 wasm=base64.b64encode((root/"target/soundwalk.wasm").read_bytes()).decode("ascii"))
    html = (here/"player.html").read_text().replace("__DATA__",json.dumps(model,allow_nan=False))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(html)
    print(args.output)


if __name__ == "__main__":
    main()
