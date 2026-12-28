import base64
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread
from time import perf_counter_ns

import numpy as np
from playwright.sync_api import sync_playwright
from correspondence import compile_map, resolve


def rejected(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(args)


authored = Path(__file__).with_name("humanoid.json").read_text()
for bad in [authored.replace('"schema": 1', '"schema": 2'),
            authored.replace('"schema": 1', '"schema":1,"schema":1'),
            authored.replace('"head"', '"hips"'),
            authored.replace('"head"', '"unknown"'),
            authored.replace('0,0,0,1', '0,0,0,0'),
            authored.replace('"units": 1', '"units": NaN')]:
    rejected(compile_map,bad,"web/CesiumMan.glb","web/Knight.glb")
rejected(compile_map,authored,"web/Knight.glb","web/CesiumMan.glb")
rejected(resolve,["arm","arm"],"arm")

run = c.CDLL("./view.so").sample_mapping
run.argtypes = [c.c_void_p,c.c_size_t]*4
rows = np.zeros((61,3,57,5),dtype=np.float32)
mapping, a, b = [Path("web",p).read_bytes() for p in ("map.json","CesiumMan.glb","Knight.glb")]
def sample(data):
    return run(data,len(data),a,len(a),b,len(b),rows.ctypes.data,rows.size)


assert sample(mapping.replace(b'"schema":1',b'"schema":2'))==0
assert sample(mapping.replace(b'"target":8,',b'"target":6,'))==0
assert sample(mapping)==18 and np.isfinite(rows).all()
rest, full, masked = rows.transpose(1,0,2,3)
assert np.flatnonzero(masked[0,:,4]).tolist()==[6,8,9,13,15,16]
legs = [22,23,24,25,26,27,28,29,30]
assert np.array_equal(rest[:,legs],masked[:,legs])
assert abs(rest[:,legs,:3]-full[:,legs,:3]).max()>.05
for hand in [6,13]:
    assert np.ptp(masked[:,hand,:3],axis=0).max()>.1
# The wrist is an unmapped intermediary. Its position still follows its parent.
assert masked[0,7,4]==0 and np.ptp(masked[:,7,:3],axis=0).max()>.1
chains = c.CDLL("./view.so").sample_chains
chains.argtypes = [c.c_void_p,c.c_size_t]*3+[c.c_uint,c.c_float,c.c_void_p,c.c_size_t]
results = np.zeros_like(rows)
def replay(repeats, strength):
    return chains(mapping,len(mapping),a,len(a),b,len(b),repeats,strength,results.ctypes.data,results.size)


assert replay(0,1)==0 and replay(129,1)==0 and replay(1,1.5)==0
assert replay(1,0)==14
assert np.array_equal(results[:,1],results[:,2])
assert replay(1,1)==14
expected = results.copy()
timings = []
for _ in range(9):
    start = perf_counter_ns()
    assert replay(1,1)==14
    mid = perf_counter_ns()
    assert replay(128,1)==14
    timings.append(((perf_counter_ns()-mid)-(mid-start))/(127*61*1000))
assert np.array_equal(expected,results)
print("Native projection median µs",np.median(timings))
assert np.array_equal(results[:,:,30,:3],np.repeat(full[:,None,30,:3],3,axis=1))
for nodes in ([6,13],[23,27]):
    dist = np.linalg.norm(results[:,:,nodes,:3]-full[:,None,nodes,:3],axis=-1)
    mean = dist.mean(axis=(0,2))
    worst = dist.max(axis=(0,2))
    axes = results[:,:,nodes,4].max(axis=(0,2))
    print("Tips",nodes,"mean",mean,"worst",worst,"axis discrepancy",axes)
    assert mean[0]>mean[1]>mean[2] and worst[2]<1e-5
    assert axes[0]>.1 and max(axes[1:])<1e-5
twist = c.CDLL("./view.so").sample_twist
twist.argtypes = chains.argtypes
arm = np.zeros(1782+61*3*1469,dtype=np.float32)
def deform(repeats, roll):
    return twist(mapping,len(mapping),a,len(a),b,len(b),repeats,roll,arm.ctypes.data,arm.size)


assert deform(1,float("nan"))==0 and deform(257,0)==0
timings = []
for _ in range(9):
    start = perf_counter_ns()
    assert deform(1,0)==486
    mid = perf_counter_ns()
    assert deform(256,0)==486
    timings.append(((perf_counter_ns()-mid)-(mid-start))/(255*61*1000))
print("Native spread and limit median µs",np.median(timings))
arms = []
for roll in [0,1.4]:
    assert deform(1,roll)==486 and np.isfinite(arm).all()
    arms.append(arm.copy())
    assert arm[:1782].min()>=0 and arm[:1782].max()<486
    mesh = arm[1782:].reshape(61,3,1469)
    assert abs(mesh[:,1,1]-.25*mesh[:,0,1]).max()<1e-5
    assert mesh[:,2,0].max()<=.15001 and abs(mesh[:,2,1]).max()<=.02501
    delta = mesh-mesh[:,0:1]
    tip = np.linalg.norm(delta[:,:,2:5],axis=-1).max(axis=0)
    axes = np.linalg.norm(delta[:,:,5:11].reshape(61,3,2,3),axis=-1).max(axis=(0,2))
    moved = np.linalg.norm(delta[:,:,11:].reshape(61,3,486,3),axis=-1).max(axis=(0,2))
    print("Roll",roll,"max position",tip,"max basis",axes,"max vertex",moved)
    assert axes[1]<1e-5 and tip[1]<.002 and moved[1]>.01
    assert tip[2]>.05 and axes[2]>.1
track = c.CDLL("./view.so").sample_roll
track.argtypes = [c.c_void_p,c.c_size_t]*3+[c.c_uint,c.c_void_p,c.c_size_t]
def turns(n):
    return track(mapping,len(mapping),a,len(a),b,len(b),n,arm.ctypes.data,arm.size)


assert turns(1)==486
arms.append(arm.copy())
times = []
for _ in range(9):
    before = perf_counter_ns()
    assert turns(1)==486
    mid = perf_counter_ns()
    assert turns(256)==486
    times.append(((perf_counter_ns()-mid)-(mid-before))/(255*61*1000))
assert np.array_equal(arm,arms[-1])
print("Native tracking median µs",np.median(times))
series = arm[1782:].reshape(61,3,1469)
t = np.arange(61)
authored_roll = np.where(t<=18,.8*t,np.where(t<52,.8*(36-t),.35*(t-52)))
expected_phase = authored_roll+arms[0][1782:].reshape(61,3,1469)[:,0,1]
phase_error = abs(expected_phase-series[:,2,0]).max()
assert phase_error<1e-5
assert np.array_equal(series[52,1,1:],series[52,2,1:])
assert abs(series[:,0,5:11]-series[:,2,5:11]).max()<1e-5
travel = np.linalg.norm(np.diff(series[:52,:,11:].reshape(52,3,486,3),axis=0),axis=-1)
print("Max phase error",phase_error,"peak vertex step before seek",travel.max(axis=(0,2)))
assert travel[:,2].max()<travel[:,1].max()
steps = abs(np.diff(np.unwrap(series[:52,1:,1],axis=0),axis=0)).max(axis=0)
print("Maximum shared driver step before seek",steps)
assert steps[1]<.25 and steps[0]>1.3
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium")
    page = browser.new_page(viewport={"width":1160,"height":670})
    page.on("pageerror",lambda e: print(e))
    page.goto(f"http://127.0.0.1:{server.server_port}/mapping.html")
    page.wait_for_function("!!window.frames3d")
    rendered = np.array(page.evaluate("Array.from(window.frames3d)"),dtype=np.float32).reshape(rows.shape)
    error = abs(rows-rendered).max()
    assert error < 1e-5
    with page.expect_download() as download:
        page.click("a")
    assert download.value.path().read_bytes()==mapping
    page.mouse.move(0,0)
    page.screenshot(path=sys.argv[1])
    before = page.locator("canvas").screenshot()
    page.fill("#tick","52")
    assert before!=page.locator("canvas").screenshot()
    print("61 samples, max native/WASM error",error,"masked leg drift",abs(rest[:,legs]-masked[:,legs]).max(),
          "hand spans",np.ptp(masked[:,[6,13],:3],axis=0))
    page.on("console",lambda msg: print(msg.text) if msg.type=="log" else None)
    page.goto(f"http://127.0.0.1:{server.server_port}/mapping.html?chains&bench")
    page.wait_for_function("!!window.frames3d")
    observed = np.array(page.evaluate("Array.from(window.frames3d)"),dtype=np.float32).reshape(rows.shape)
    error = abs(observed-expected).max()
    print("Skipped joints max native/WASM error",error)
    assert error<1e-5
    page.screenshot(path=Path(sys.argv[1]).with_name("chains.png"))
    page.goto(f"http://127.0.0.1:{server.server_port}/mapping.html?twist&bench")
    page.wait_for_function("!!window.arm")
    for roll,native in zip(["0","1.4","track"],arms,strict=True):
        if roll=="track":
            page.screenshot(path=Path(sys.argv[1]).with_name("twist.png"))
            page.fill("#tick","6")
            page.locator("#tick").blur()
        if roll!="0":
            page.select_option("select",roll)
        encoded = page.evaluate("""()=>{
            const bytes=new Uint8Array(window.arm.buffer);
            let raw="";
            for(let i=0;i<bytes.length;i+=8192) raw+=String.fromCharCode(...bytes.subarray(i,i+8192));
            return btoa(raw);
        }""")
        observed = np.frombuffer(base64.b64decode(encoded),dtype="<f4")
        error = abs(observed-native).max()
        print("Arm native/WASM max error",roll,error)
        assert error<1e-5
    page.screenshot(path=Path(sys.argv[1]).with_name("turns.png"))
    browser.close()
