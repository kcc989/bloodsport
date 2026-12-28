"""Run the existing Signal Field native entry point repeatedly in one Linux process."""
import argparse
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

root = Path(__file__).resolve().parents[2]
field = root / "examples/draw/field"
build = root / "target/field"


def resident():
    with open("/proc/self/statm") as f:
        return int(f.read().split()[1])*os.sysconf("SC_PAGE_SIZE")


def run(folder, cycles):
    if not 1 <= cycles <= 10000:
        raise ValueError("expected 1 to 10000 cycles")
    folder.mkdir()
    wgpu = Path(os.environ["WGPU_HOME"]).resolve()
    # Reuse the same C entry point, checks, shader embeds and cleanup as native.sh.
    host = folder / "field-run.so"
    subprocess.run(["clang", "-std=c23", "-O2", "-fPIC", "-shared", "-Wall",
                    "--embed-dir=" + str(field), "-I" + str(build), "-I" + str(wgpu / "include"),
                    "-I" + str(root / "vendor/bloodshot/src/linux"), "-I" + str(root / "backends/gfx-wgpu"),
                    field / "native.c", "-L" + str(build), "-lfield", "-L" + str(wgpu / "lib"),
                    "-lwgpu_native", "-Wl,-rpath," + str(build) + ":" + str(wgpu / "lib"),
                    "-o", host], check=True, timeout=45)
    lib = c.CDLL(str(host))
    lib.main.argtypes = []
    lib.main.restype = c.c_int
    hashes = {}
    samples = []
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        before = Path.cwd()
        try:
            os.chdir(tmp)
            for cycle in range(1, cycles+1):
                if lib.main() != 0:
                    raise RuntimeError(f"entry failed at cycle {cycle}")
                for name in ("first", "moved", "rebuilt", "again"):
                    path = Path(name + ".rgba")
                    if path.stat().st_size != 640*384*4:
                        raise RuntimeError(f"short readback at cycle {cycle}")
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    path.unlink()
                    if hashes.setdefault(name, digest) != digest:
                        raise RuntimeError(f"{name} changed at cycle {cycle}")
                if not (hashes["moved"] == hashes["rebuilt"] == hashes["again"] != hashes["first"]):
                    raise RuntimeError("unexpected frame sequence")
                if cycle == 1 or cycle == cycles or cycle % 10 == 0:
                    samples.append(dict(cycle=cycle, rss_bytes=resident(), seconds=round(time.monotonic()-start, 3)))
        finally:
            os.chdir(before)
    report = dict(cycles=cycles, samples=samples, rgba=hashes,
                  blood_library=hashlib.sha256((build / "libfield.so").read_bytes()).hexdigest(),
                  host=hashlib.sha256(host.read_bytes()).hexdigest())
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(samples[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--cycles", type=int, default=100)
    args = parser.parse_args()
    run(args.destination.resolve(), args.cycles)
