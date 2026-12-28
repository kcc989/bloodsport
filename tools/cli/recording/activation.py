"""Watch focus changes only on the recording Chromium window (Linux/X11)."""
import ctypes as c
from contextlib import contextmanager
import secrets


class ClassHint(c.Structure):
    _fields_ = [("name", c.c_void_p), ("app", c.c_void_p)]


@contextmanager
def activation():
    """Arm on Enter. Never select keyboard events, titles, pixels or the root window."""
    x = c.CDLL("libX11.so.6")
    x.XOpenDisplay.restype = c.c_void_p
    display = c.c_void_p(x.XOpenDisplay(None))
    if not display:
        raise ValueError("X11 activation check unavailable")
    token = "Bloodsport-" + secrets.token_hex(12)
    target = None
    event = (c.c_long * 24)()

    def verify():
        nonlocal target
        active = c.c_ulong()
        mode = c.c_int()
        x.XGetInputFocus(display, c.byref(active), c.byref(mode))
        if active.value <= 1:
            raise ValueError("cancelled on uncertain focus")
        if target is None:
            hint = ClassHint()
            if not x.XGetClassHint(display, active, c.byref(hint)):
                raise ValueError("cannot verify active recorder window")
            try:
                if not hint.app or c.string_at(hint.app) != token.encode():
                    raise ValueError("recording window is not active")
            finally:
                x.XFree(c.c_void_p(hint.name))
                x.XFree(c.c_void_p(hint.app))
            target = active.value
            x.XSelectInput(display, active, 1 << 21)  # FocusChangeMask
            x.XSync(display, 0)
            x.XGetInputFocus(display, c.byref(active), c.byref(mode))
        if target != active.value or x.XCheckTypedWindowEvent(display, active, 10, c.byref(event)):
            raise ValueError("cancelled on focus loss")

    try:
        yield token, verify
    finally:
        x.XCloseDisplay(display)
