"""Legacy native draw capture registration."""
import os
import subprocess
from pathlib import Path

SIZE = (640, 400)
DEFAULT = [[320, 200], [160, 200]]
DRAW = Path(__file__).resolve().parents[2] / "target/draw"


def render(tmp, inputs):
    if (type(inputs) is not list or not 1 <= len(inputs) <= 256 or any(
            type(p) is not list or len(p) != 2 or any(
                type(v) is not int or not 0 <= v < limit for v, limit in zip(p, SIZE))
            for p in inputs)):
        raise ValueError("expected 1..256 [x,y] integer pairs inside 640x400")
    if not (DRAW / "capture").is_file():
        raise ValueError("build examples/draw/build.sh with WGPU_HOME first")
    env = os.environ.copy()
    libs = [str(DRAW)]
    if env.get("WGPU_HOME"):
        libs.append(str(Path(env["WGPU_HOME"]).resolve() / "lib"))
    if env.get("LD_LIBRARY_PATH"):
        libs.append(env["LD_LIBRARY_PATH"])
    env["LD_LIBRARY_PATH"] = os.pathsep.join(libs)
    payload = str(len(inputs)) + "\n" + "".join(f"{x} {y}\n" for x, y in inputs)
    lines = subprocess.check_output([DRAW / "capture", "--stream"], env=env,
                                    cwd=tmp, input=payload, text=True).splitlines()
    if (len(lines) != len(inputs) + 2 or not lines[0].startswith("Adapter ")
            or not lines[1].startswith("Type ")):
        raise ValueError("unexpected capture response, rebuild examples/draw")
    times = []
    for i, (x, y) in enumerate(inputs):
        row = lines[i+2].split()
        if len(row) != 5 or row[:4] != ["Frame", str(i), str(x), str(y)]:
            raise ValueError(f"invalid readback timing or input at frame {i}")
        times.append(int(row[4]))
    return dict(size=list(SIZE), renderer=lines[0][8:], adapter_type=lines[1][5:],
                timing="native draw through blocking readback", durations_ns=times)
