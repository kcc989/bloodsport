"""Continuous time, independent instance phases and CPU playback comparisons."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import struct
from threading import Thread
from time import perf_counter_ns

import numpy as np
from playwright.sync_api import sync_playwright

web = Path("web")
lib = c.CDLL("./rates.so")
span = [c.c_void_p,c.c_size_t]
lib.open_rates.argtypes = span
lib.open_rates.restype = c.c_uint64
lib.close_rates.argtypes = [c.c_uint64]
lib.close_rates.restype = None
lib.step_rates.argtypes = [c.c_uint64]+span*4
lib.step_rates.restype = c.c_uint
raw = (web/"frames.glb").read_bytes()
start = perf_counter_ns()
key = lib.open_rates(raw,len(raw))
assert key
print("Open and bake ms",(perf_counter_ns()-start)/1e6,flush=True)

# Independently read node 49's authored translation keys from this fixed GLB.
end = 20+struct.unpack_from("<I",raw,12)[0]
doc = json.loads(raw[20:end])
clip = doc["animations"][0]
sampler, = [clip["samplers"][t["sampler"]] for t in clip["channels"]
            if t["target"] == {"node":49,"path":"translation"}]
assert sampler["interpolation"] == "LINEAR"
def read(name,channels):
    a = doc["accessors"][sampler[name]]
    view = doc["bufferViews"][a["bufferView"]]
    at = end+8+view.get("byteOffset",0)+a.get("byteOffset",0)
    return np.frombuffer(raw,"<f4",a["count"]*channels,at).reshape(-1,channels)

keys, heights = read("input",1).ravel(),read("output",3)[:,1]
assert np.ptp(heights)>.04
# This authored clip starts and ends at the same root height.
assert heights[0]==heights[-1]

def step(times,strides,output,points=None):
    return lib.step_rates(key,times.ctypes.data,times.size,strides.ctypes.data,strides.size,
                          output.ctypes.data,output.size,points.ctypes.data if points is not None else None,
                          points.size if points is not None else 0)

def summary(values):
    return np.percentile(values,[50,95,99],method="nearest").round(5).tolist()

def verify(times,result):
    a,b = times.T
    dy = np.interp(b,keys,heights)-np.interp(a,keys,heights)
    assert np.max(np.abs(dy-result[:,495]))<1e-6
    events = np.zeros(len(a),np.uint32)
    for bit,t in enumerate(np.array([0,.117,.401,.715],np.float32)):
        hit = np.where(b<a,(t>a)|(t<=b),(t>a)&(t<=b))
        events += hit.astype(np.uint32)<<bit
    assert np.array_equal(events,result[:,501])

# A sample every 1/120 s, including the clip seam and both endpoints.
path = np.arange(97)/120
pairs = np.stack([np.maximum(0,path-1/120),path],1).astype("<f4")
pairs.tofile(web/"path.bin")
poses = {}
row = np.empty((1,502),"<f4")
for stride in [0,1,2,4]:
    vertices = np.empty((len(path),3716,3),"<f4")
    for idx,t in enumerate(pairs):
        assert step(t,np.array([stride],"<u4"),row,vertices[idx])
        verify(t[None,:],row)
    poses[stride] = vertices
    vertices[::7].tofile(web/f"pose-{stride}.bin")
    delta = vertices-poses[0]
    error = np.linalg.norm(delta,axis=2)
    velocity = np.linalg.norm(np.diff(delta,axis=0),axis=2)
    print("stride",stride,"position RMS / max",np.sqrt((error**2).mean()),error.max(),
          "max step difference",velocity.max(),"max seam",np.linalg.norm(vertices[0]-vertices[-1],axis=1).max())
    assert np.isfinite(vertices).all() and error.max()<{0:1e-6,1:.006,2:.022,4:.07}[stride]
    if stride: assert np.max(np.abs(delta[::2*stride])) < 1e-5

# A rate change can cause an instantaneous pop. A caller can defer the
# change to a common sample boundary at the cost of some response time.
jumps = np.linalg.norm(poses[1]-poses[4],axis=2)
assert jumps[::8].max()<1e-5
print("60 to 15 Hz switch error, any sample / shared boundary",jumps.max(),jumps[::8].max())

# One hundred measured frames, alternating the order of the three cases.
for count in [50,200]:
    all_times = (.0371+np.arange(111)[:,None]/60+np.arange(count)[None,:]*.137)%.8
    pairs = np.stack([all_times[:-1],all_times[1:]],axis=2).astype("<f4")
    pairs.tofile(web/f"times-{count}.bin")
    result = np.empty((count,502),"<f4")
    strides = np.empty(count,"<u4")
    cases = np.stack([np.zeros_like(strides),np.full_like(strides,2),
                      np.resize(np.array([0,1,2,4],"<u4"),count)])
    costs = [[],[],[]]
    for frame,times in enumerate(pairs):
        timelines = []
        for k in range(3):
            mode = (frame+k)%3
            strides[:] = cases[mode]
            before = perf_counter_ns()
            assert step(times,strides,result)
            elapsed = (perf_counter_ns()-before)/1e6
            if frame>=10: costs[mode].append(elapsed)
            if frame==109: result.tofile(web/f"result-{count}-{mode}.bin")
            timelines.append(result[:,492:].copy())
        verify(times,result)
        assert np.array_equal(timelines[0],timelines[1]) and np.array_equal(timelines[0],timelines[2])
    print("native",count,"exact / 30 Hz / mixed",*[summary(v) for v in costs],flush=True)
strides[0]=5
assert not step(times,strides,result)
lib.close_rates(key)
strides[0]=0
assert not step(times,strides,result)

class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy","same-origin")
        self.send_header("Cross-Origin-Embedder-Policy","require-corp")
        super().end_headers()
    def log_message(self,*args):
        pass

with ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=web)) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium")
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    print("Chromium",browser.version,page.evaluate("async()=> (await import('./bench.js')).bench()"))
    browser.close()
    server.shutdown()
