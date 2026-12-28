"""Offline oracle for the two pinned GLBs and a derived one-joint binding."""
import bisect
from copy import deepcopy
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import struct
import sys
from threading import Thread
from playwright.sync_api import sync_playwright

web = Path("web")
cube = (web/"AnimatedMorphCube.glb").read_bytes()
parts = (web/"MorphPrimitivesTest.glb").read_bytes()
end = 20+struct.unpack_from("<I",cube,12)[0]
doc = json.loads(cube[20:end])
blob = cube[end+8:][:doc["buffers"][0]["byteLength"]]


def encode(meta, binary=blob):
    text = json.dumps(meta,separators=(",",":")).encode()
    text += b" "*(-len(text)%4)
    binary += bytes(-len(binary)%4)
    return (struct.pack("<4s4I",b"glTF",2,28+len(text)+len(binary),len(text),0x4e4f534a)
            + text + struct.pack("<II",len(binary),0x004e4942) + binary)


def read(i):
    acc = doc["accessors"][i]
    offset = doc["bufferViews"][acc["bufferView"]].get("byteOffset",0)
    width = {"SCALAR":1,"VEC3":3}[acc["type"]]
    scalar = "H" if acc["componentType"]==5123 else "f"
    return struct.unpack_from("<"+scalar*width*acc["count"],blob,offset)


# The derivative adds an actual glTF skin. A noncommuting 90 degree rotation
# makes adding the offsets after skinning numerically distinguishable.
bound = deepcopy(doc)
bound["nodes"][0]["skin"] = 0
bound["nodes"].append({"rotation":[0,0,2**-0.5,2**-0.5],"translation":[0.002,0.003,0]})
bound["scenes"][0]["nodes"].append(1)
bound["skins"] = [{"joints":[1]}]
binary = blob
for name,row in [("JOINTS_0",bytes(4)),("WEIGHTS_0",bytes([255,0,0,0]))]:
    bound["meshes"][0]["primitives"][0]["attributes"][name] = len(bound["accessors"])
    bound["accessors"].append(dict(type="VEC4",componentType=5121,count=24,
        bufferView=len(bound["bufferViews"]),normalized=name=="WEIGHTS_0"))
    bound["bufferViews"].append(dict(buffer=0,byteOffset=len(binary),byteLength=96))
    binary += row*24
bound["buffers"][0]["byteLength"] = len(binary)
rig = encode(bound,binary)
(web/"bound.glb").write_bytes(rig)

call = c.CDLL("./view.so").deform
call.argtypes = [c.c_void_p,c.c_size_t,c.c_uint,c.c_float,c.c_void_p,c.c_size_t]
call.restype = c.c_uint
row = (c.c_float*218)()


def run(data,mode=0,t=0):
    return call(data,len(data),mode,t,row,len(row))


for mode,n in [(2,21),(3,9)]:
    assert run(parts,mode)==n and row[0]==0.5
assert run(cube)==24 and run(rig,1)==24
node = deepcopy(doc)
node["nodes"][0]["weights"] = [-0.25,1.25]
assert run(encode(node),4)==24 and row[0]==-0.25 and row[1]==1.25
step = deepcopy(doc)
step["animations"][0]["samplers"][0]["interpolation"] = "STEP"
assert run(encode(step),0,0.02)==24 and row[0]==row[1]==0
cubic = deepcopy(doc)
cubic["animations"][0]["samplers"][0]["interpolation"] = "CUBICSPLINE"
cubic["accessors"][10]["count"] = 2
cubic["accessors"][11]["count"] = 12
assert run(encode(cubic),0,0)==24 and row[0]==read(11)[2]
assert run(cube,t=float("nan"))==0
for mutate in [
    lambda d:d["accessors"][4].update(count=23),
    lambda d:d["accessors"][4].update(sparse={"count":1}),
    lambda d:d["accessors"][4].update(byteOffset=10000),
    lambda d:d["accessors"][11].update(count=253),
    lambda d:d["nodes"][0].update(weights=[1]),
    lambda d:d["meshes"][0].update(weights=[0,1,2]),
    lambda d:d["animations"][0]["channels"].append(d["animations"][0]["channels"][0]),
]:
    bad = deepcopy(doc)
    mutate(bad)
    assert run(encode(bad))==0
bad = bytearray(blob)
struct.pack_into("<f",bad,doc["bufferViews"][11]["byteOffset"],float("inf"))
assert run(encode(doc,bad))==0

streams = [read(i) for i in [2,0,4,3,5,7,6,8]]
streams[2:2] = [[0]*72]
packed = [v for group in range(3) for vertex in range(24)
          for stream in streams[group*3:group*3+3] for v in stream[vertex*3:vertex*3+3]]
times,values = read(10),read(11)
sample = [0,1.5,3.5]+[i/16 for i in range(69)]
reference = []
peak = 0
for mode,data in enumerate([cube,rig]):
    for t in sample:
        assert run(data,mode,t)==24
        i = min(len(times)-2,bisect.bisect_right(times,t)-1)
        f = min(1,(t-times[i])/(times[i+1]-times[i]))
        w = [values[2*i+j]*(1-f)+values[2*i+2+j]*f for j in range(2)]
        expected = [packed[k]+w[0]*packed[k+216]+w[1]*packed[k+432] for k in range(216)]
        if mode:
            for k in range(0,216,9):
                expected[k:k+2] = [0.002-expected[k+1],0.003+expected[k]]
        peak = max(peak,max(abs(a-b) for a,b in zip(row,w+expected)))
        reference.extend(row)
print("native max error",peak,flush=True)
assert peak<2e-6
(web/"case.json").write_text(json.dumps(dict(samples=sample,reference=reference,streams=packed,indices=read(9))))

from sparse import test_prepared
test_prepared(bound,binary,encode,sample,reference,web)
from snapshot import snapshots
snapshots(web,parts,sample,reference,read(9))
from cache import test_cache
test_cache(web,sample,reference)

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width":1112,"height":978})
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    result = page.evaluate("async () => (await import('./check.js')).check()")
    print(result)
    assert result["wasmError"]<2e-6 and result["gpuError"]<2e-6
    from io import BytesIO
    from PIL import Image, ImageChops
    shots = [Image.open(BytesIO(c.screenshot())).convert("RGB") for c in page.locator("canvas").all()]
    assert len(shots)==6
    for i in [0,3]:
        for j in [1,2]:
            delta = ImageChops.difference(shots[i],shots[i+j])
            changed = sum(max(pixel)>16 for pixel in delta.get_flattened_data())
            assert changed>1000
            print("changed pixels",i,i+j,changed)
    page.screenshot(path=sys.argv[1])
    page.evaluate("closeDemo()")
    browser.close()
    server.shutdown()
