"""Application-defined mapping of raw collider measurements to visible streams."""
import hashlib
import math
from pathlib import Path
import platform

HERE = Path(__file__).resolve().parent
BUILD = HERE.parents[2] / "target/terrain-probe"
WEB = BUILD / "web"
SCHEMA = "terrain.contacts.v1"
FIELDS = ("pose.x", "pose.y", "pose.z", "pose.qx", "pose.qy", "pose.qz", "pose.qw",
          "contact.normal_y", "contact.separation")


def decode(action):
    if (type(action) is not dict or set(action) != {"body", "surface", "steps"}
            or any(type(n) is not int for n in action.values())
            or not 0 <= action["steps"] <= 60
            or action["body"] not in (2, 3) or action["surface"] not in (0, 1)):
        raise ValueError("expected a body 2..3, surface 0..1 and 0..60 steps")
    return action["body"], action["surface"], action["steps"]


def observation(frame, count, values):
    if (count < 0 or len(values) != (9 if count else 7)
            or any(type(v) not in (float, int) or not math.isfinite(v) for v in values)):
        raise ValueError("invalid terrain readback")
    return {"sim.frame": frame, "contact.count": count,
            **{key: float(v) for key, v in zip(FIELDS, values)}}


def provenance(chromium=None):
    files = [WEB / "terrain.bpsc", HERE / "measure.py", HERE / "transport.py"]
    if chromium:
        files.extend([WEB / "drop.wasm", WEB / "solver.wasm", WEB / "sandbox.html", HERE / "browser.py"])
    else:
        files.append(BUILD / "drop.so")
    return dict(backend="chromium-wasm" if chromium else "native", chromium=chromium,
                architecture=platform.machine(), python=platform.python_version(),
                sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
