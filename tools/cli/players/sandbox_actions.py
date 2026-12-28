"""Same bounded inputs for the browser controls and native sandbox API."""
import math

SCHEMA = "sandbox.actions.v1"


def decode(action):
    if action in ("reset", "observe"):
        return action, 0, 0
    if type(action) is dict and set(action) == {"step"}:
        n = action["step"]
        if type(n) is int and 1 <= n <= 60:
            return "step", n, 0
    if type(action) is dict and set(action) == {"body", "impulse"}:
        i, x = action["body"], action["impulse"]
        if (type(i) is int and 0 <= i <= 255 and type(x) in (int, float)
                and math.isfinite(x) and abs(x) <= 100):
            return "push", i, x
    raise ValueError("expected observe, reset, step 1..60 or a body and bounded X impulse")


def observation(frame, lines, changed, accepted):
    return {"sim.frame": frame, "sim.lines": lines, "sim.changed": changed,
            "sim.accepted": accepted}
