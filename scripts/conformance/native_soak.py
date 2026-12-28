"""Run the existing Signal Field native entry point repeatedly in one Linux process."""
import argparse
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


def resident(process):
    with open(f"/proc/{process.pid}/statm") as f:
        return int(f.read().split()[1])*os.sysconf("SC_PAGE_SIZE")


def wait(process, cycle):
    """Skip the adapter lines, up to the end of a cycle."""
    for line in process.stdout:
        if line == "done\n":
            return
    raise RuntimeError(f"entry failed at cycle {cycle}")


def run(folder, cycles):
    if not 1 <= cycles <= 10000:
        raise ValueError("expected 1 to 10000 cycles")
    folder.mkdir()
    # The same program, checks and cleanup as native.sh.
    subprocess.run([field / "native.sh", "--build"], check=True, timeout=300)
    host = build / "field-native"
    hashes = {}
    samples = []
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        with subprocess.Popen([host, "soak", field, root / "packages/gfx"], cwd=tmp, text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
            wait(process, 0)
            for cycle in range(1, cycles+1):
                process.stdin.write("next\n")
                process.stdin.flush()
                wait(process, cycle)
                for name in ("first", "moved", "rebuilt", "again"):
                    path = Path(tmp, name + ".rgba")
                    if path.stat().st_size != 640*384*4:
                        raise RuntimeError(f"short readback at cycle {cycle}")
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    path.unlink()
                    if hashes.setdefault(name, digest) != digest:
                        raise RuntimeError(f"{name} changed at cycle {cycle}")
                if not (hashes["moved"] == hashes["rebuilt"] == hashes["again"] != hashes["first"]):
                    raise RuntimeError("unexpected frame sequence")
                if cycle == 1 or cycle == cycles or cycle % 10 == 0:
                    samples.append(dict(cycle=cycle, rss_bytes=resident(process), seconds=round(time.monotonic()-start, 3)))
            process.stdin.close()
            if process.wait(timeout=30) != 0:
                raise RuntimeError("the program failed after its last cycle")
    report = dict(cycles=cycles, samples=samples, rgba=hashes,
                  host=hashlib.sha256(host.read_bytes()).hexdigest())
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(samples[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--cycles", type=int, default=100)
    args = parser.parse_args()
    run(args.destination.resolve(), args.cycles)
