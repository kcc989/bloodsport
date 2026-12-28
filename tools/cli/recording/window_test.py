"""Private Xvfb interaction helper. Does not read pixels or listen for global input."""
import ctypes as c
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "players"))
from private_display import private_display


def exercise(self, argv, result, name, active, steps, lose_focus=False, stdout=None):
    with patch.dict(os.environ), private_display() as display:
        proc = subprocess.Popen(argv, stdout=stdout)
        x, xt = c.CDLL("libX11.so.6"), c.CDLL("libXtst.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        # Prevent Xlib's default process exit from bypassing display cleanup.
        handler = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)(lambda *_: 0)
        x.XSetErrorHandler.restype = c.c_void_p
        previous = x.XSetErrorHandler(handler)
        d = c.c_void_p(x.XOpenDisplay(display.encode()))
        try:
            self.assertTrue(d)
            deadline = time.monotonic()+90
            while time.monotonic() < deadline:
                listing = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True, timeout=3)
                found = re.search(rf'(0x[0-9a-f]+) "{re.escape(name)} \| Enter to record', listing)
                if found:
                    break
                self.assertIsNone(proc.poll())
                time.sleep(.03)
            self.assertTrue(found)
            window = int(found[1], 16)
            root = x.XDefaultRootWindow(d)
            target = x.XCreateSimpleWindow(d, root, 0, 0, 40, 40, 0, 0, 0)
            x.XMapWindow(d, target)
            for focus in (window, target, window):
                x.XSetInputFocus(d, focus, 2, 0)
                x.XSync(d, 0)
                time.sleep(.09)
            def key_event(key, state):
                code = x.XKeysymToKeycode(d, key)
                xt.XTestFakeKeyEvent(d, code, state, 0)
                x.XSync(d, 0)
            key_event(0xff0d, 1)
            key_event(0xff0d, 0)
            deadline = time.monotonic()+6
            while active not in subprocess.check_output(
                    ["xwininfo", "-root", "-tree"], text=True, timeout=3):
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.03)
            commands = [(0x71,.02)]
            if not lose_focus:
                commands.extend([*steps, (0xff0d,.02)])
            for key, delay in commands:
                key_event(key, 1)
                time.sleep(delay)
                key_event(key, 0)
                time.sleep(.16)
            if lose_focus:
                if lose_focus == "tab":
                    # Move keyboard focus from the canvas to the next control.
                    key_event(0xff09, 1)
                    key_event(0xff09, 0)
                else:
                    x.XSetInputFocus(d, target, 2, 0)
                    x.XSync(d, 0)
                self.assertEqual(proc.wait(timeout=12), 1)
                self.assertFalse(result.exists())
                return
            self.assertEqual(proc.wait(timeout=100), 0)
        finally:
            if d:
                x.XCloseDisplay(d)
            x.XSetErrorHandler(c.c_void_p(previous))
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
