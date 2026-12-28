"""Run three independent native and browser clients against one committed SDK archive."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

here = Path(__file__).resolve().parent
root = here.parents[1]
fixtures = {
    "sweep": (here / "minimal", {"gfx"}),
    "mobile": (here / "mobile", {"bs_math", "bs_scene", "gfx"}),
    "glider": (root / "examples/glider", {"animation", "bloodshot", "physics", "gfx"}),
}


def verify(folder, digest, revision):
    results = {}
    for name, (_, expected) in fixtures.items():
        app = folder / name
        lock = json.loads((app / "sdk/sdk.lock.json").read_text())
        report = json.loads((app / "report.json").read_text())
        if (lock["revision"] != revision or report["revision"] != revision
                or lock["archive_sha256"] != digest or report["archive"] != digest
                or report["app"] != name):
            raise ValueError(f"{name}: mixed source revisions or archive digests")
        if (set(lock["packages"]) != expected or set(lock["hosts"]) != expected & {"gfx", "physics"}
                or any(p["caps"] or p["allow_ffi"] != (k == "physics")
                       for k, p in lock["packages"].items())):
            raise ValueError(f"{name}: dependency or grant mismatch")
        cases = report["scenarios"]
        if name == "mobile" and not all(c.get("recreated") for c in cases):
            raise ValueError("missing device recovery evidence")
        results[name] = dict(packages=sorted(expected), packets=report["frames"]*len(cases),
                             captures=len(cases), max_rgb=max(c["max_rgb"] for c in cases),
                             byte_identical=all(c["native"] == c["wasm"] for c in cases))
    return dict(revision=revision, archive=digest, results=results)


def main(folder):
    folder = folder.resolve()
    folder.mkdir()
    archive = folder / "kit.tar.gz"
    start = time.monotonic()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    subprocess.run([sys.executable, root / "scripts/sdk.py", archive, "--with-hosts"],
                   check=True, timeout=60)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    for name, (application, _) in fixtures.items():
        client = folder / name
        subprocess.run([sys.executable, here / "build.py", application, client, "--archive", archive],
                       check=True, timeout=420 if name == "glider" else 120)
        subprocess.run([sys.executable, here / "check.py", client], check=True, timeout=120)
    summary = verify(folder, digest, revision)
    summary["elapsed_seconds"] = round(time.monotonic()-start, 1)
    output = json.dumps(summary, indent=2)
    (folder / "matrix.json").write_text(output + "\n")
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new folder for the archive, builds and reports")
    main(parser.parse_args().destination)
