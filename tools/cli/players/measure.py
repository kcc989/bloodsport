"""Application-defined mapping of raw collider measurements to visible streams."""
import hashlib
import math
import json
from pathlib import Path
import platform

HERE = Path(__file__).resolve().parent
BUILD = HERE.parents[2] / "target/terrain-probe"
WEB = BUILD / "web"
FIELDS = ("pose.x", "pose.y", "pose.z", "pose.qx", "pose.qy", "pose.qz", "pose.qw")
POINT = ("x", "y", "z", "nx", "ny", "nz", "separation", "friction", "restitution")


def schema(request):
    for command in request["commands"]:
        action = json.loads(command)
        if isinstance(action, str) or isinstance(action, dict) and action.get("full"):
            return "terrain.contacts.v2"
    return "terrain.contacts.v1"


def decode(action):
    if (type(action) is not dict or set(action) - {"full"} != {"body", "surface", "steps"}
            or type(action.get("full", False)) is not bool
            or any(type(action[key]) is not int for key in ("body", "surface", "steps"))
            or not 0 <= action["steps"] <= 60
            or action["body"] not in (2, 3) or action["surface"] not in (0, 1)):
        raise ValueError("expected a body 2..3, surface 0..1 and 0..60 steps")
    return action["body"], action["surface"], action["steps"]


def observation(frame, count, values, full):
    if (not 0 <= count <= 64 or len(values) != 7 + 10 * count
            or any(type(v) not in (float, int) or not math.isfinite(v) for v in values)):
        raise ValueError("invalid terrain readback or contact budget exceeded")
    result = {"sim.frame": frame, "contact.count": count,
              **{key: float(v) for key, v in zip(FIELDS, values)}}
    groups = {}
    for offset in range(7, len(values), 10):
        label = values[offset]
        point = tuple(float(v) if v else 0.0 for v in values[offset+1:offset+10])
        groups.setdefault(label, []).append(point)
    ordered = sorted(sorted(points) for points in groups.values())
    if full:
        result["contact.manifolds"] = [[dict(zip(POINT, p)) for p in group] for group in ordered]
    if count:
        first = ordered[0][0] if full else next(iter(groups.values()))[0]
        result.update({"contact.normal_y": first[4], "contact.separation": first[6]})
    return result


def provenance(chromium=None):
    files = [WEB / "terrain.bpsc", HERE / "measure.py", HERE / "transport.py"]
    if chromium:
        files.extend([WEB / "drop.wasm", WEB / "solver.wasm", WEB / "sandbox.html", HERE / "browser.py"])
    else:
        files.append(BUILD / "drop.so")
    return dict(backend="chromium-wasm" if chromium else "native", chromium=chromium,
                architecture=platform.machine(), python=platform.python_version(),
                sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})


def command(action):
    """Named input for the live controller, or a traditional batch command."""
    if isinstance(action, str):
        advance = {"observe": 0, "step": 1, "pair": 2, "ten": 10, "push-step": 1, "push-pair": 2}
        if action not in advance:
            raise ValueError("unknown sandbox input")
        return dict(body=2, surface=0, full=True, steps=advance[action])
    return action
