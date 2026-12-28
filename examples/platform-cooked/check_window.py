"""Only run inside a dedicated 1024x768 Xvfb. Uses XTest on this display."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import ctypes as c
from hashlib import sha256
import os
import json
from pathlib import Path
import re
import signal
import subprocess
import shutil
import time

from PIL import ImageGrab, ImageChops

display = os.environ["DISPLAY"]
if os.environ.get("COOKED_XVFB") != display:
    raise SystemExit("Set COOKED_XVFB to the dedicated Xvfb DISPLAY")
x = c.CDLL("libX11.so.6")
xt = c.CDLL("libXtst.so.6")
x.XOpenDisplay.restype = c.c_void_p
d = c.c_void_p(x.XOpenDisplay(None))
assert d


def find_window(title):
    listing = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True)
    match = re.search(r'(0x[0-9a-f]+) "' + re.escape(title) + r'".*? (\d+)x(\d+)\+(\d+)\+(\d+)', listing)
    if match:
        return tuple(int(v, 0) for v in match.groups())


def wait_for(title):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(proc.stdout.read())
        result = find_window(title)
        if result:
            return result
        time.sleep(.01)
    raise AssertionError(title)


def key(sym):
    code = x.XKeysymToKeycode(d, sym)
    assert code
    for state in [1, 0]:
        xt.XTestFakeKeyEvent(d, code, state, 0)
    x.XSync(d, 0)


def capture():
    _, w, h, left, top = win
    time.sleep(.24)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        image = ImageGrab.grab(xdisplay=display).crop((left, top, left+w, top+h))
        if len(image.getcolors(1000000)) > 30:
            return image
        time.sleep(.04)
    raise AssertionError("No shaded mesh visible")


def motion():
    # Two samples can straddle a turning point and have the same pose.
    first = capture()
    for _ in range(3):
        delta = ImageChops.difference(first, capture()).convert("L").histogram()
        if sum(delta[16:]) > 300:
            print("Moving pixels", sum(delta[16:]))
            return
    raise AssertionError("Stationary window")


viewer = [str(Path.cwd() / "viewer"), str(Path.cwd() / "list.wgsl")]
ready = "Ready | R reload | P pause | 1-4 seek | Space replay | Esc close"
pin = sha256(Path("cooked/manifest.json").read_bytes()).hexdigest()
proc = subprocess.Popen([*viewer, pin], cwd="cooked",
                        stdout=subprocess.PIPE, text=True,
                        env={**os.environ, "SDL_VIDEODRIVER": "x11"})
try:
    win = wait_for(ready)
    x.XSetInputFocus(d, win[0], 2, 0)
    x.XSync(d, 0)
    motion()
    phases = []
    for code in "12342":
        key(ord(code))
        phases.append(capture())
    assert phases[1].tobytes() == phases[4].tobytes() == capture().tobytes()
    assert phases[1].tobytes() != phases[3].tobytes()
    phases[1].save("native-quarter.png")
    key(ord("p"))
    motion()
    key(ord("r"))
    wait_for("Loading | C cancel")
    time.sleep(.045)
    key(ord("c"))
    wait_for(ready.replace("Ready", "Cancelled"))
    motion()
    key(ord("r"))
    wait_for("Loading | C cancel")
    ready = ready.replace("Ready", "Unchanged")
    wait_for(ready)
    x.XResizeWindow(d, win[0], 600, 320)
    x.XSync(d, 0)
    win = wait_for(ready)
    assert win[1:3] == (600, 320)
    key(0x20)
    motion()
    key(0xff1b)
    report = proc.communicate(timeout=10)[0]
    print(report)
    samples = [(int(t), float(y)) for t,y in re.findall(r"Phase (\d+) Y ([0-9e+.-]+)", report)]
    assert [t for t,y in samples] == [0,60,120,180,60], samples
    ys = [y for t,y in samples]
    assert ys[1] == ys[4] and ys[1] > ys[0]+.3 and ys[3] < ys[0]-.3
    Path("phases.json").write_text(json.dumps(ys))
    assert re.search(r"Adapters [1-9]\d*, Vulkan [1-9]\d*, selected backend",report), report
    assert proc.returncode == 0 and report.count("Ready (1) 61440 indices") == 1 and "Unchanged (0)" in report
    assert re.search(r"Cancelled \(-8\) 61440 indices, [1-9]\d* frames", report)
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)


# Unpinned development directory. Keep the original cooked fixture untouched.
shutil.copytree("cooked","sandbox")
ready = ready.replace("Unchanged","Ready")
proc = subprocess.Popen(viewer, cwd="sandbox",
                        stdout=subprocess.PIPE, text=True,
                        env={**os.environ,"SDL_VIDEODRIVER":"x11"})
def install(folder, name):
    tmp = Path("sandbox/incoming")
    shutil.copyfile(Path(folder,name),tmp)
    tmp.replace(Path("sandbox",name))


def reload_as(title, during=None, trigger="r"):
    key(ord(trigger))
    wait_for("Loading | C cancel")
    if during:
        during()
    wait_for(ready.replace("Ready",title))


try:
    win = wait_for(ready)
    x.XSetInputFocus(d, win[0], 2, 0)
    x.XSync(d, 0)
    key(ord("2"))
    old = capture()
    for trigger in "rvrvrv":
        reload_as("Unchanged", trigger=trigger)
        assert old.tobytes() == capture().tobytes()
    install("variant","mesh.bmas")
    reload_as("Rejected", trigger="v")
    assert old.tobytes() == capture().tobytes()
    install("cooked","mesh.bmas")
    reload_as("Rejected", lambda: install("variant","manifest.json"), "v")
    assert old.tobytes() == capture().tobytes()
    install("variant","mesh.bmas")
    reload_as("Rejected")  # New manifest and mesh, old clip
    assert old.tobytes() == capture().tobytes()
    install("variant","clip.bmas")
    reload_as("Cancelled", lambda: key(ord("c")))
    assert old.tobytes() == capture().tobytes()
    install("variant","clip.bmas")
    edited=time.monotonic_ns()
    time.sleep(.05)
    reload_as("Ready", trigger="v")
    key(ord("2"))
    new = capture()
    new.save("native-reloaded.png")
    delta = sum(ImageChops.difference(old,new).convert("L").histogram()[16:])
    assert delta > 300, delta
    print("Native replacement changed pixels", delta)
    for name in ("mesh.bmas","clip.bmas","manifest.json"):
        install("cooked",name)
    restored=time.monotonic_ns()
    time.sleep(.05)
    reload_as("Ready")
    key(ord("2"))
    assert capture().tobytes()==old.tobytes()
    key(0xff1b)
    report = proc.communicate(timeout=10)[0]
    print(report)
    assert proc.returncode == 0 and "Rejected (-13)" in report and "Rejected (-10)" in report
    trace = [int(i) for i in re.findall(r"Revision (\d+)", report)]
    assert trace == [1]*11+[2,3], trace
    rows = [dict(part.split("=") for part in line.split()) for line in re.findall(r"Timing (.+)",report)]
    assert len(rows)==len(trace) and rows[1]["reuse"]=="0"
    for row in rows[2:7:2]+rows[7:9]:
        assert row["reuse"]=="1" and float(row["upload"])==0
    assert all(row["pulls"]=="19" for row in rows[1:7])
    assert all(row["reuse"]=="0" for row in rows[1:7:2])
    present = [float(n) for n in re.findall(r"First present ([0-9.]+) ms",report)]
    assert len(present)==3
    for row,stamp,latency in zip(rows[-2:],(edited,restored),present[-2:]):
        wait=(int(row["start"])-stamp)/1e6
        assert wait>=50 and row["reuse"]=="0"
        print("Native budget",row["budget"],"poll wait",wait,"edit to present",wait+latency)
    Path("revisions.json").write_text(json.dumps(trace))
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)

# Same four-pull budget in both modes. Stop only this disposable viewer
# during a pull, queue a seek, then let the application drain it on resume.
staged = "Staged | Enter apply | C cancel"
proc = subprocess.Popen(viewer, cwd="sandbox",
                        stdout=subprocess.PIPE, text=True,
                        env={**os.environ,"SDL_VIDEODRIVER":"x11"})


def attempt(hold, title, action=None):
    key(ord("g" if hold else "v"))
    wait_for("Loading | C cancel")
    proc.send_signal(signal.SIGSTOP)
    try:
        key(ord("3"))
        time.sleep(.08)
    finally:
        proc.send_signal(signal.SIGCONT)
    if hold:
        wait_for(staged)
        assert capture().tobytes()==third.tobytes()
        key(ord("2"))
        assert capture().tobytes()==old.tobytes()
        if action=="edit":
            install("cooked","manifest.json")
        key(ord("c") if action=="cancel" else 0xff0d)
    wait_for(ready.replace("Ready",title))


def replace_files(folder):
    for name in ("mesh.bmas","clip.bmas","manifest.json"):
        install(folder,name)


try:
    win = wait_for(ready)
    x.XSetInputFocus(d, win[0], 2, 0)
    x.XSync(d, 0)
    key(ord("3"))
    third = capture()
    assert third.tobytes()!=old.tobytes()
    key(ord("2"))
    attempt(False,"Unchanged")
    assert capture().tobytes()==third.tobytes()
    attempt(True,"Unchanged")
    assert capture().tobytes()==old.tobytes()
    replace_files("variant")
    key(ord("g"))
    wait_for(staged)
    wait_for(ready.replace("Ready","Expired"))
    assert capture().tobytes()==old.tobytes()
    attempt(True,"Cancelled","cancel")
    assert capture().tobytes()==old.tobytes()
    attempt(True,"Rejected","edit")
    assert capture().tobytes()==old.tobytes()
    install("variant","manifest.json")
    attempt(False,"Ready")
    key(ord("2"))
    assert capture().tobytes()==new.tobytes()
    replace_files("cooked")
    reload_as("Ready",trigger="v")
    key(ord("2"))
    assert capture().tobytes()==old.tobytes()
    replace_files("variant")
    attempt(True,"Ready")
    key(ord("2"))
    assert capture().tobytes()==new.tobytes()
    key(0xff1b)
    report = proc.communicate(timeout=10)[0]
    print("Concurrent input and 80 ms stall", report)
    assert proc.returncode == 0 and "Rejected (-13)" in report
    trace = [int(i) for i in re.findall(r"Revision (\d+)",report)]
    assert trace == [1,1,1,1,1,1,2,3,4], trace
    assert report.count("Phase 120 Y") >= 7
    assert report.count("Hold frames=")==5 and "Expired (-16)" in report
    assert re.search(r"Queue revision 4 [0-9.]+ ms",report)
    Path("held.json").write_text(json.dumps(trace))
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)
    x.XCloseDisplay(d)
