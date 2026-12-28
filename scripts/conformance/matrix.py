"""Run independent native and browser clients against one committed SDK archive."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import subprocess
import sys
import time

here = Path(__file__).resolve().parent
root = here.parents[1]
fixtures = {
    "sweep": (here / "minimal", {"gfx"}),
    "edges": (here / "edges", {"gfx", "input"}),
    "mobile": (here / "mobile", {"bs_math", "bs_scene", "gfx"}),
    "glider": (root / "examples/glider", {"animation", "bloodshot", "physics", "gfx"}),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def artifacts(app, report):
    # Use fixed paths and directories, never filenames supplied by the report.
    paths = [app / p for p in ("report.json", "workspace.blood", "libtrace.so", "trace.h",
                                "capture", "rebuild.py", "check.py")]
    for sub in ("app", "native", "sdk", "web"):
        paths.extend(p for p in (app / sub).rglob("*") if p.is_file())
    for i in range(len(report["scenarios"])):
        paths.extend(app / f"{host}-{i}.png" for host in ("browser", "native"))
    hashes = {p.relative_to(app).as_posix(): sha(p) for p in sorted(paths)}
    if not {"libtrace.so", "web/app.wasm", "sdk/sdk.lock.json"} <= report["sha256"].keys() or any(
            hashes.get(path) != value for path, value in report["sha256"].items()):
        raise ValueError(f"{app.name}: checked artifact changed")
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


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
        adapter = "indexed" if name == "mobile" else "triangle"
        if lock.get("gfx_adapters") != sorted([adapter, "native"]):
            raise ValueError(f"{name}: unexpected graphics adapter")
        cases = report["scenarios"]
        config = json.loads((app / "web/conformance.json").read_text())
        if (config["name"] != name or report["frames"] != config["frames"] or not cases
                or [(c["label"], c["tick"]) for c in cases] != [
                    (c["label"], c["capture"]) for c in config["scenarios"]]
                or any(not 0 <= c["max_rgb"] <= 1 for c in cases)):
            raise ValueError(f"{name}: capture mismatch")
        if name == "edges" and len(report.get("pointer_tips", [])) != 3:
            raise ValueError("missing pointer evidence")
        if name == "mobile" and not all(c.get("recreated") for c in cases):
            raise ValueError("missing device recovery evidence")
        results[name] = dict(packages=sorted(expected), graphics=adapter,
                             native=report["native_adapter"], browser=report["browser"],
                             webgpu=report["adapter"], artifacts_sha256=artifacts(app, report),
                             packets=report["frames"]*len(cases),
                             captures=len(cases), max_rgb=max(c["max_rgb"] for c in cases),
                             byte_identical=all(c["native"] == c["wasm"] for c in cases))
    return dict(revision=revision, archive=digest, results=results)


def recheck(folder):
    saved = json.loads((folder / "matrix.json").read_text())
    current = verify(folder, sha(folder / "kit.tar.gz"), saved["revision"])
    if current["results"] != saved["results"]:
        raise ValueError("saved matrix differs from local artifacts")
    print("Verified saved projects and captures for", saved["revision"])


def main(folder):
    folder = folder.resolve()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=root):
        raise ValueError("use a clean checkout for reproducible application and harness sources")
    folder.mkdir()
    archive = folder / "kit.tar.gz"
    start = time.monotonic()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    subprocess.run([sys.executable, root / "scripts/sdk.py", archive, "--with-hosts"],
                   check=True, timeout=60)
    digest = sha(archive)
    for name, (application, _) in fixtures.items():
        client = folder / name
        subprocess.run([sys.executable, here / "build.py", application, client, "--archive", archive],
                       check=True, timeout=420 if name == "glider" else 120)
        if name == "glider":
            subprocess.run(["blood", "test", "app"], cwd=client, check=True, timeout=120)
        subprocess.run([sys.executable, client / "check.py", client], check=True, timeout=120)
    summary = verify(folder, digest, revision)
    summary["platform"] = dict(system=platform.system(), architecture=platform.machine(),
                               blood=subprocess.check_output(["blood", "--version"], text=True).strip(),
                               rust=subprocess.check_output(["rustc", "-V"], text=True).strip(),
                               bgpu=(Path(os.environ["WGPU_HOME"]) / "bgpu-revision").read_text().strip())
    summary["elapsed_seconds"] = round(time.monotonic()-start, 1)
    output = json.dumps(summary, indent=2)
    (folder / "matrix.json").write_text(output + "\n")
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new folder for the archive, builds and reports")
    parser.add_argument("--verify", action="store_true", help="recheck saved files without running them")
    args = parser.parse_args()
    (recheck if args.verify else main)(args.destination)
