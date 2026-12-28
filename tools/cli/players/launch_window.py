#!/usr/bin/env python3
"""Drive only a private Xvfb display and sample the SDL launch window."""
from contextlib import contextmanager
import ctypes as c
import json
import os
from pathlib import Path
import re
import select
import struct
import subprocess
import sys
import tempfile
import time

from PIL import ImageGrab

import launch_shared
from transport import emit

ROOT = Path(__file__).resolve().parents[3]
NATIVE = ROOT / "target/interactive-platform/native"
GPU = Path(os.environ.get("WGPU_HOME", ROOT / ".tools/wgpu-v29.0.1.1"))


@contextmanager
def private_display():
    # FamilyWild matches the display number allocated by -displayfd.
    with tempfile.TemporaryDirectory() as tmp:
        auth = Path(tmp) / "auth"
        cookie = os.urandom(16)
        auth.write_bytes(struct.pack(">HHHH", 65535, 0, 0, 18) + b"MIT-MAGIC-COOKIE-1"
                         + struct.pack(">H", 16) + cookie)
        with subprocess.Popen(["Xvfb", "-displayfd", "1", "-auth", auth, "-nolisten", "tcp",
                               "-screen", "0", "1024x768x24", "-noreset"], stdout=subprocess.PIPE) as host:
            try:
                if not select.select([host.stdout], [], [], 10)[0]:
                    raise RuntimeError("Xvfb startup timeout")
                display = ":" + str(int(host.stdout.readline()))
                os.environ.update(DISPLAY=display, XAUTHORITY=str(auth), SDL_VIDEODRIVER="x11")
                yield display
            finally:
                host.terminate()
                host.wait(timeout=5)


def run(display, proc, request, shared):
    x = c.CDLL("libX11.so.6")
    xt = c.CDLL("libXtst.so.6")
    x.XOpenDisplay.restype = c.c_void_p
    d = c.c_void_p(x.XOpenDisplay(display.encode()))
    if not d:
        raise RuntimeError("private display unavailable")

    def window(status):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(proc.stdout.read())
            listing = subprocess.run(["xwininfo", "-root", "-tree"], capture_output=True,
                                     timeout=3, text=True).stdout
            match = re.search(r'(0x[0-9a-f]+) "Launch \| ' + re.escape(status) +
                              r' \| (\d+)x(\d+)".*? \d+x\d+\+(\d+)\+(\d+)', listing)
            if match:
                return tuple(int(v, 0) for v in match.groups())
            time.sleep(.03)
        raise RuntimeError("missing native window " + status)

    def key(sym):
        code = x.XKeysymToKeycode(d, sym)
        if not code:
            raise RuntimeError("unknown key")
        for state in (1, 0):
            xt.XTestFakeKeyEvent(d, code, state, 0)
        x.XSync(d, 0)

    def sample(win, wanted):
        _, w, h, left, top = win
        deadline = time.monotonic() + 5
        while True:
            image = ImageGrab.grab(bbox=(left, top, left+w, top+h), xdisplay=display)
            rows = [n for n in range(h) if image.getpixel((w//2,n))[1] > 105]
            y = (rows[0]+rows[-1])/(2*h) if rows else -1
            state = "ground" if .78 < y < .88 else "air" if .06 < y < .62 else "other"
            if state == wanted or not wanted or time.monotonic() >= deadline:
                return image, state
            time.sleep(.01)

    try:
        win = window("Space to jump")
        x.XSetInputFocus(d, win[0], 2, 0)
        x.XSync(d, 0)
        paused = False

        def step(action):
            nonlocal win, paused
            if action in ("pause", "resume"):
                paused = action == "pause"
                x.XSetInputFocus(d, 1 if paused else win[0], 2, 0)
                x.XSync(d, 0)
                win = window("Paused" if paused else "Space to jump")
            elif action == "space":
                key(0x20)
            elif action == "click":
                xt.XTestFakeMotionEvent(d, 0, win[3]+100, win[4]+100, 0)
                for state in (1, 0):
                    xt.XTestFakeButtonEvent(d, 1, state, 0)
                x.XSync(d, 0)
            elif action == "stop":
                key(0xff1b)
                output = proc.communicate(timeout=10)[0]
                if proc.returncode or not output.endswith("Stopped\n"):
                    raise RuntimeError("unclean shutdown")
                return {"window.status":"Stopped", "window.position":"inactive", "window.width":0}, None
            elif action != "settle":
                raise ValueError("unsupported action")
            wanted = None if paused else "air" if action in ("space", "click") else "ground"
            image, position = sample(win, wanted)
            if wanted == "ground":
                time.sleep(.2)
                image, position = sample(win, wanted)
            return {"window.status":"Paused" if paused else "Running",
                    "window.position":position, "window.width":win[1]}, image.save

        if shared:
            def checkpoint(action):
                launch_shared.validate(action, paused)
                values, capture = step(action)
                return launch_shared.observe(action, values["window.status"], values["window.position"]), capture

            files = [Path(__file__), NATIVE / "launch", NATIVE / "libscene.so", GPU / "lib/libwgpu_native.so"]
            emit(launch_shared.SCHEMA, request, checkpoint,
                 launch_shared.provenance("SDL2 on private Xvfb, wgpu-native", files))
            if paused:
                x.XSetInputFocus(d, win[0], 2, 0)
                x.XSync(d, 0)
                window("Space to jump")
            key(0xff1b)
            output = proc.communicate(timeout=10)[0]
            if proc.returncode or not output.endswith("Stopped\n"):
                raise RuntimeError("unclean shutdown")
        else:
            emit("launch.x11.v1", request, step)
    finally:
        x.XCloseDisplay(d)


def main(shared=False):
    if shared and sys.argv[1:] == ["--interactive"]:
        request = dict(commands=(line.strip() for line in sys.stdin))
    else:
        request = json.load(sys.stdin)
        if request["start"] or request["snapshot"] is not None or len(request["commands"]) > 64:
            sys.exit("expected a fresh sequence of up to 64 actions")
    with private_display() as display:
        libs = os.pathsep.join([str(NATIVE), str(GPU / "lib"), os.getenv("LD_LIBRARY_PATH", "")]).rstrip(":")
        with subprocess.Popen([NATIVE / "launch"], stdout=subprocess.PIPE, text=True,
                              env={**os.environ, "LD_LIBRARY_PATH":libs}) as proc:
            try:
                run(display, proc, request, shared)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)
