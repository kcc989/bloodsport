"""Compare visible transition histories and destination timelines."""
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
lib = c.CDLL("./fades.so")
span = [c.c_void_p,c.c_size_t]
lib.open_player.argtypes = span
lib.open_player.restype = c.c_uint64
lib.close_player.argtypes = [c.c_uint64]
lib.close_player.restype = None
lib.step_player.argtypes = [c.c_uint64]+[c.c_uint]*4+span*2
lib.step_player.restype = c.c_uint
raw = (web/"Fox.glb").read_bytes()

# Switch every tick during the last burst. Include two Walk seams.
sequence = np.repeat([0,2,1,0,2,1,2,0,1,2,0,1], [80,44,9,5,19,192,51,6,13,45,34,64]).tolist()
sequence += [0,1,2]*32+[0]*50
(web/"sequence.json").write_text(json.dumps(sequence))

def trace(mode, flags=3):
    key = lib.open_player(raw,len(raw))
    assert key
    rows = np.empty((len(sequence),82),np.float32)
    mesh = np.empty((1728,3),np.float32)
    costs = []
    for tick, (clip,row) in enumerate(zip(sequence,rows),1):
        draw = tick==132
        args = (row.ctypes.data,row.size,mesh.ctypes.data,mesh.size if draw else 0)
        if tick==142:
            assert not lib.step_player(key,tick+1,clip,mode,flags,*args)
            assert not lib.step_player(key,tick,3,mode,flags,*args)
        start = perf_counter_ns()
        assert lib.step_player(key,tick,clip,mode,flags,*args)
        if not draw: costs.append((perf_counter_ns()-start)/1000)
        if draw and flags==3: mesh.tofile(web/f"mesh{mode}.bin")
    lib.close_player(key)
    assert not lib.step_player(key,tick+1,0,mode,flags,*args)
    if flags==3:
        print("native us",mode,np.percentile(costs,[50,95,99]))
        rows.tofile(web/f"trace{mode}.bin")
    return rows

rows = [trace(i) for i in range(3)]
assert np.isfinite(rows).all()
assert all(np.array_equal(r[:,78:],rows[0][:,78:]) for r in rows)
disabled = trace(2,0)
assert not disabled[:,78:].any() and np.array_equal(disabled[:,:78],rows[2][:,:78])
switch = np.flatnonzero(np.diff(sequence))+1
# Independently interpolate the fixture's translation keys at both ends.
end = 20+struct.unpack_from("<I",raw,12)[0]
doc = json.loads(raw[20:end])
def track(clip):
    sampler, = [clip["samplers"][ch["sampler"]] for ch in clip["channels"]
                if ch["target"]=={"node":4,"path":"translation"}]
    assert sampler.get("interpolation","LINEAR")=="LINEAR"
    def values(field,n):
        a = doc["accessors"][sampler[field]]
        view = doc["bufferViews"][a["bufferView"]]
        offset = end+8+view.get("byteOffset",0)+a.get("byteOffset",0)
        return np.frombuffer(raw,"<f4",a["count"]*n,offset).reshape(-1,n)
    keys = values("input",1).ravel()
    t = np.arange(round(keys[-1]*120)+1)/120
    return np.diff([np.interp(t,keys,c) for c in values("output",3).T]).T

tracks = [track(a) for a in doc["animations"]]
assert list(map(len,tracks))==[410,85,139]
age = 0
for i,clip in enumerate(sequence):
    if i in switch: age = 0
    phase = age%[410,85,139][clip]
    assert rows[0][i,78]=={0:1,14:2}.get(phase,0)
    assert np.allclose(rows[0][i,79:],tracks[clip][phase],atol=0.00002)
    if age>=29: assert all(np.array_equal(row[i],rows[0][i]) for row in rows)
    age+=1
assert np.ptp(rows[0][:,79:])>0.001
def norm(v):
    return np.linalg.norm(v,axis=-1)
positions = np.array(rows)[:,:,:78].reshape(3,-1,26,3)
jump = norm(positions[:,switch]-positions[:,switch-1]).max(axis=2)
velocity = norm(np.diff(positions,n=2,axis=1)[:,switch-2]*120).max(axis=2)
feet = norm((positions-positions[0])[:,:,[21,25]])
for metric in (jump, velocity, feet):
    print(np.percentile(metric,[50,95,100],axis=tuple(range(1,metric.ndim))).T)
print("interruptions",len(switch),"root range",np.ptp(rows[0][:,79:],axis=0))
assert jump[2].mean()<jump[0].mean() and velocity[2].mean()<velocity[1].mean()
class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy","same-origin")
        self.send_header("Cross-Origin-Embedder-Policy","require-corp")
        super().end_headers()
    def log_message(self,*args):
        pass

with ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=web)) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium",args=["--enable-unsafe-swiftshader"])
    page = browser.new_page()
    errors = []
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.wait_for_function("document.querySelector('output').textContent.length>0")
    page.click("#pause")
    print("Chromium",browser.version,page.evaluate("verify()"))
    page.click("text=Run")
    page.click("#pause")
    page.wait_for_timeout(390)
    page.click("text=Walk")
    page.wait_for_timeout(75)
    page.click("#pause")
    page.screenshot(path="comparison.png")
    assert page.inner_text("#pause")=="Play" and not errors,errors
    browser.close()
    server.shutdown()
