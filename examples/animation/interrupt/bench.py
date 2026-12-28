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
lib.open_human.argtypes = span
lib.open_human.restype = c.c_uint64
lib.close_player.argtypes = [c.c_uint64]
lib.close_player.restype = None
lib.step_player.argtypes = [c.c_uint64]+[c.c_uint]*4+span*3
lib.step_player.restype = c.c_uint
raw = (web/"Fox.glb").read_bytes()

# Switch every tick during the last burst. Include two Walk seams.
sequence = np.repeat([0,2,1,0,2,1,2,0,1,2,0,1], [80,44,9,5,19,192,51,6,13,45,34,64]).tolist()
sequence += [0,1,2]*32+[0]*50
(web/"sequence.json").write_text(json.dumps(sequence))

def trace(mode, flags=3, repeat=False):
    key = (lib.open_human if mode>=10 else lib.open_player)(raw,len(raw))
    assert key
    width = [82,82,82,89,91,91,91,91,94,94,265,265][mode]
    solver = [0,1,2,2,3,4,3,4,5,5,4,5][mode]
    rows = np.empty((len(sequence),width),np.float32)
    mesh = np.empty((1728,3),np.float32)
    costs = []
    switches = []
    for tick, (clip,row) in enumerate(zip(sequence,rows),1):
        draw = tick==132 and mode<10
        args = (row.ctypes.data,row.size,mesh.ctypes.data,mesh.size if draw else 0)
        args = ((supports[tick-1].ctypes.data,10) if mode>=3 else (None,0))+args
        if tick==142:
            assert not lib.step_player(key,tick+1,clip,solver,flags,*args)
            assert not lib.step_player(key,tick,3,solver,flags,*args)
        start = perf_counter_ns()
        assert lib.step_player(key,tick,clip,solver,flags,*args)
        if not draw:
            costs.append((perf_counter_ns()-start)/1000)
            if tick>1 and sequence[tick-2]!=clip: switches.append(costs[-1])
        if draw and flags==3 and not repeat: mesh.tofile(web/f"mesh{mode}.bin")
    lib.close_player(key)
    assert not lib.step_player(key,tick+1,0,solver,flags,*args)
    if flags==3 and not repeat:
        print("native us",mode,np.percentile(costs,[50,95,99]),"switch",np.percentile(switches,[50,95]))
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
def track(clip,rate=120,node=4):
    sampler, = [clip["samplers"][ch["sampler"]] for ch in clip["channels"]
                if ch["target"]=={"node":node,"path":"translation"}]
    assert sampler.get("interpolation","LINEAR")=="LINEAR"
    def values(field,n):
        a = doc["accessors"][sampler[field]]
        view = doc["bufferViews"][a["bufferView"]]
        offset = end+8+view.get("byteOffset",0)+a.get("byteOffset",0)
        return np.frombuffer(raw,"<f4",a["count"]*n,offset).reshape(-1,n)
    keys = values("input",1).ravel()
    t = np.arange(round(keys[-1]*rate)+1)/rate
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
# Two independent supports. Slew a deliberately impossible target out and back.
t = np.arange(len(sequence))
supports = np.zeros((len(t),2,5),np.float32)
for j in range(2):
    supports[:,j,1] = 1.5*np.sin(t*.018+j)
    supports[:,j,2] = 2*np.cos(t*.023+j)
    supports[:,j,3] = .04*np.sin(t*.014+j)
    for lo,hi in [(52,150),(205,353),(532,667)]:
        u = np.clip(np.minimum(t-lo-j*3,hi-t-j*3)/12,0,1)
        supports[:,j,4] += u*u*(3-2*u)
supports[:,1,2] -= np.clip(60-np.abs(t-280),0,50)
supports.tofile(web/"supports.bin")
solved = trace(3)
assert np.array_equal(solved,trace(3,repeat=True))
assert np.array_equal(solved[:,78:82],rows[2][:,78:82])
assert solved[:,82].max()<=5 and np.abs(np.diff(solved[:,82])).max()<=.50001
assert np.array_equal(solved[-20:,:78],rows[2][-20:,:78])
placed = solved[:,:78].reshape(-1,26,3)
side = np.array([7,-7])
theta = supports[:,:,3]
goals = supports[:,:,:3]+np.stack([side*np.cos(theta)-32*np.sin(theta),
    np.ones_like(theta),-side*np.sin(theta)-32*np.cos(theta)],axis=2)
before = positions[2][:,[21,25]]-goals
after = placed[:,[21,25]]-goals
assert np.allclose(norm(after),solved[:,[84,87]],atol=.0001)
assert np.allclose(norm(before),solved[:,[83,86]],atol=.0001)
held = supports[:,:,4]==1
deficit = solved[:,[85,88]]
assert np.allclose(norm(after)[held],deficit[held],atol=.002)
assert np.any(held & (deficit>30))
assert norm(after)[held & (deficit<.001)].max()<.001
assert norm(np.diff(placed,axis=0))[switch-1].max()<3
assert norm(np.diff(placed,axis=0))[np.diff(supports[:,:,4],axis=0).min(axis=1)<0].max()<3
for mask in (held, held & (deficit<.001),held & (deficit>=.001)):
    print("foot samples",mask.sum())
    for v in (before,after):
        both = mask[1:] & mask[:-1]
        print("peak error, relative speed",norm(v)[mask].max(),norm(np.diff(v,axis=0))[both].max()*120)
print("drop",solved[:,82].max(),"switch step",norm(np.diff(placed,axis=0))[switch-1].max(),
      "release step",norm(np.diff(placed,axis=0))[np.diff(supports[:,:,4],axis=0).min(axis=1)<0].max())

half_ticks = [track(a,240) for a in doc["animations"]]
# Change matching modes mid-Walk over three loops. The entry policy owns
# the half-rate timestamp until the clip actually changes.
key = lib.open_player(raw,len(raw))
assert key
for i in range(510):
    solver,width = [(5,94),(2,89),(3,91),(4,91)][i%4]
    row = np.empty(width,np.float32)
    args = (key,i+1,1,solver,3,supports[80].ctypes.data,10,row.ctypes.data,width,None,0)
    assert lib.step_player(*args)
    if i==0: offset = int(row[90])*2
    phase = (offset+i)%170
    assert row[78]==int(phase==0)+2*int(phase==29)
    assert np.allclose(row[79:82],half_ticks[1][phase],atol=.00002)
    assert not lib.step_player(*args)
lib.close_player(key)

extra = [10,11] if (web/"Knight.glb").exists() else []
for mode in [4,5,8,6,7,9]+extra:
    if mode==10:
        raw = (web/"Knight.glb").read_bytes()
        end = 20+struct.unpack_from("<I",raw,12)[0]
        doc = json.loads(raw[20:end])
        half_ticks = [track(doc["animations"][a],240,49) for a in [36,72,48]]
        supports[:,:,:3]*=.01
        supports[:,:,1]+=.045
        supports[:,0,0]=.07
        supports[:,1,0]=-.07
        supports.tofile(web/"human.bin")
        side=np.array([.13,-.13])
        goals=supports[:,:,:3]+np.stack([side*np.cos(theta),np.full_like(theta,.1),-side*np.sin(theta)],axis=2)
    if mode==6:
        supports[:,:,4]=0
        for k in range(0,len(sequence),60):
            u=np.clip(np.minimum(t-k,k+60-t)/10,0,1)
            supports[:,(k//60)%2,4]+=u*u*(3-2*u)
        supports[:,1,2]=2*np.cos(t*.023+1)
        held=supports[:,:,4]==1
        goals[:,:,2]=supports[:,:,2]-side*np.sin(theta)-32*np.cos(theta)
        supports.tofile(web/"alternating.bin")
    replay = trace(mode)
    assert np.array_equal(replay,trace(mode,repeat=True))
    shifted = replay[:,90]
    assert np.all(shifted==np.floor(shifted))
    if mode in [4,6]: assert not shifted.any()
    if mode in [8,9,11]:
        accepted = replay[:,91]==1
        fallback = replay[:,91]==-1
        print("accepted / fallback",accepted.sum(),fallback.sum())
        assert accepted.any()
        if mode==9: assert fallback.any()
        assert np.all(np.isin(np.flatnonzero(accepted|fallback),switch))
        assert not np.any(replay[accepted,92:94]>[30,400])
        assert np.all((replay[fallback,92:94]>[30,400]).any(axis=1))
    for i,clip in enumerate(sequence):
        if i==0 or i in switch: age=0
        else: assert shifted[i]==shifted[i-1]
        stride = 1 if clip==1 else 2
        period = len(half_ticks[clip])//2
        phase = (int(shifted[i])*2+age*stride)%(2*period)
        assert abs(replay[i,89]-phase/240)<.000001
        assert min(shifted[i],period-shifted[i])<=66
        assert np.allclose(replay[i,79:82],half_ticks[clip][phase:phase+stride].sum(axis=0),atol=.00002)
        assert replay[i,78]==int(phase==0)+2*int(phase<30<=phase+stride)
        age+=1
    joints = replay[:,94:].reshape(-1,57,3) if mode>=10 else replay[:,:78].reshape(-1,26,3)
    diff = joints[:,[23,27] if mode>=10 else [21,25]]-goals
    residual = norm(diff)[held]
    missed = (replay[:,[85,88]][held]>=.001).sum()
    assert np.allclose(residual,replay[:,[84,87]][held],atol=.0001)
    speeds = norm(np.diff(diff,axis=0))[held[1:]&held[:-1]]*120
    jumps = norm(np.diff(joints,axis=0))[switch-1].max(axis=1)
    if mode<8: assert missed=={4:127,5:127,6:32,7:24}[mode]
    print("held",held.sum())
    print("phase",mode,"selected",np.count_nonzero(shifted[switch]),"unreachable",missed)
    for label,v in zip(["raw","after","speed","drop","jump"],[replay[:,[83,86]][held],residual,speeds,replay[:,82],jumps]):
        print(label,v.mean(),np.percentile(v,[95,100]))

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
    page.click("text=Compare planted feet")
    page.wait_for_function("document.querySelector('aside').textContent.includes('Weight 1.00')")
    page.click("text=Run")
    page.wait_for_timeout(310)
    page.click("text=Walk")
    page.wait_for_timeout(65)
    page.click("#pause")
    page.screenshot(path="contacts.png")
    page.check("input >> nth=1")
    page.click("#pause")
    page.wait_for_function("parseFloat(document.querySelector('aside').textContent.split('/').pop())>1")
    page.uncheck("input >> nth=0")
    page.wait_for_function("document.querySelector('aside').textContent.includes('Weight 0.00')")
    assert not errors,errors
    page.click("text=Compare phase selection")
    page.wait_for_function("document.querySelector('aside').textContent.includes('Start')")
    page.click("text=Walk")
    page.wait_for_timeout(260)
    page.click("text=Run")
    page.wait_for_timeout(145)
    page.click("#pause")
    page.screenshot(path="phase.png")
    assert not errors,errors
    page.click("text=Compare motion limits")
    page.wait_for_function("document.querySelector('output').textContent.length>0")
    page.click("text=Walk")
    page.wait_for_function("/Accepted|Fallback/.test(document.querySelector('aside').textContent)")
    page.wait_for_timeout(215)
    page.click("#pause")
    page.screenshot(path="limits.png")
    if extra:
        page.goto(f"http://127.0.0.1:{server.server_port}/?human")
        page.wait_for_function("document.querySelector('output').textContent.length>0")
        page.click("#pause")
        print("Knight",page.evaluate("verify()"))
        page.click("text=Run")
        page.click("#pause")
        page.wait_for_timeout(370)
        page.click("text=Walk")
        page.wait_for_timeout(150)
        page.click("#pause")
        page.screenshot(path="human.png")
    assert not errors,errors
    browser.close()
    server.shutdown()
