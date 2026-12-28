"""Build four independent service consumers from one local host archive."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from build import here, root


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(folder):
    folder = folder.resolve()
    folder.mkdir()
    start = time.monotonic()
    archive = folder / "kit.tar.gz"
    python = sys.executable

    def invoke(seconds, *args):
        subprocess.run(args, check=True, cwd=root, timeout=seconds)

    invoke(60, python, root / "scripts/sdk.py", archive, "--with-hosts")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    summary = dict(revision=revision, archive=digest(archive), clients={})

    def record(name, project, packages, hosts, outputs):
        lock = json.loads((project / "sdk/sdk.lock.json").read_text())
        if (lock["archive_sha256"] != summary["archive"] or lock["revision"] != revision
                or set(lock["packages"]) != packages or set(lock["hosts"]) != hosts):
            raise ValueError(f"{name}: unexpected installation")
        for pkg, metadata in lock["packages"].items():
            caps = ["Fs"] if pkg in ("audio", "bloodsport.audio") else []
            if metadata["caps"] != caps or metadata["allow_ffi"] != (pkg in ("physics", "bloodsport.nav")):
                raise ValueError(f"{name}: unexpected grants on {pkg}")
        files = {file: digest(project / file) for file in ["sdk/sdk.lock.json", *outputs]}
        summary["clients"][name] = dict(packages=sorted(packages), hosts=sorted(hosts), sha256=files)

    invoke(240, root / "examples/assets/client.sh", archive, folder / "cooked")
    record("cooked", folder / "cooked/client", {"assets", "animation", "bloodshot"}, {"assets"},
           ["sample", "web/reader.wasm", "web/native.json", "web/manifest.json"])
    invoke(300, python, here / "audio.py", folder / "audio", "--archive", archive)
    record("audio", folder / "audio", {"audio", "bloodsport.audio"}, {"bloodsport.audio"},
           ["sdk/target/mix", "sdk/target/voices.wasm", "sdk/target/audio.wav", "sdk/target/spatial.wav"])
    invoke(120, python, here / "build.py", here / "edges", folder / "edges", "--archive", archive)
    invoke(120, python, here / "check.py", folder / "edges")
    record("edges", folder / "edges", {"input", "gfx"}, {"gfx"},
           ["libtrace.so", "web/app.wasm", "report.json"])
    invoke(480, python, here / "build.py", here / "pilot", folder / "pilot", "--archive", archive)
    invoke(60, python, here / "pilot/check.py", folder / "pilot")
    record("pilot", folder / "pilot", {"bloodsport.nav", "physics"}, {"bloodsport.nav", "physics"},
           ["libtrace.so", "web/app.wasm", "web/solver.wasm", "web/avoid.wasm", "report.json"])
    summary["elapsed_seconds"] = round(time.monotonic()-start, 1)
    (folder / "services.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"All four service workspaces passed at {revision} in {summary['elapsed_seconds']} s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory for the kit and independent builds")
    run(parser.parse_args().destination)
