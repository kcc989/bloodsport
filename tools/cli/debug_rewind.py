"""Make a launch training app, rewind it and compare jumping with staying on the ground."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def exercise(cli, folder, kit=None):
    folder.mkdir(parents=True)

    def call(*args, error=None):
        p = subprocess.run([cli, *args], cwd=folder, text=True, capture_output=True, timeout=600)
        if error:
            require(p.returncode == 1 and error in p.stderr, f"{args}: {p.stderr}")
        else:
            require(p.returncode == 0, f"{args}: {p.stderr}")
            return p.stdout

    def read(name):
        return json.loads((folder / name).read_bytes())

    def write(name, value):
        (folder / name).write_text(json.dumps(value, indent=2) + "\n")

    config = json.loads(call("new", "training", "--template", "physics", *(["--kit", kit] if kit else [])))
    original = folder / "training"
    if kit:
        # Make absolute starter paths stale and use the moved application's build helper.
        original = original.rename(folder / "relocated")
    require(config["rewind"]["protocol"] == json.loads(call("describe"))["rewind"]["protocol"],
            "missing checkpoint registration")
    scene = original / "app/scene.blood"
    source = scene.read_text()
    training = source.replace("0.0, 6.8, 0.0", "0.0, 7.25, 0.0")
    require(source != training, "unexpected launch scene")
    scene.write_text(training)
    project = ("--project", original.name)
    call("check", *project)
    call("test", *project)
    content = read(original.name + "/web/content.json")
    content["fields"]["scale"] = .75
    prefix = [dict(steps=8)] * 7 + [dict(steps=8, content=content)]
    suffix = [dict(steps=steps) for steps in (3, 8, 5)]
    write("jump.json", prefix + [dict(suffix[0], key="Space"), *suffix[1:]])
    write("wait.json", suffix)
    result = {}
    for backend in ("native", "web"):
        if kit:
            subprocess.run([sys.executable, "-I", original / "build.py", "--target", backend, "--output", backend],
                           cwd=folder, timeout=600, check=True)
            receipt = read(backend + "/solver-build.json")
            require(receipt["kit"] == config["kit"], "changed kit")
            artifact = receipt["application"]
            require(hashlib.sha256((folder / backend / artifact["name"]).read_bytes()).hexdigest()
                    == artifact["sha256"], "application digest mismatch")
            solver = receipt["solver"]
            require(solver["name"] == ("solver.wasm" if backend == "web" else "libbloodsport_rapier.a")
                    and hashlib.sha256((folder / backend / solver["name"]).read_bytes()).hexdigest()
                    == solver["sha256"], "solver digest mismatch")
        else:
            call("build", *project, "--target", backend, "--output", backend)
        save = backend + "-save"
        alt = backend + "-wait"
        command = ("rewind", *project, "--build", backend, "--backend", backend)
        created = json.loads(call(*command, "--inputs", "jump.json", "--at", "8", "--output", save))
        require(created["saved_tick"] == 64 and created["verified_suffix"] == 3, "wrong checkpoint")
        resumed = json.loads(call(*command, "--resume", save, "--branch", "wait.json", "--output", alt))
        require(resumed["branch_difference"] is not None, "expected jump to change motion")
        jumped = read(alt + "/replayed.json")
        waited = read(alt + "/branch.json")["observations"]
        require(jumped == read(save + "/observations.json")[8:], "replayed observations changed")
        require(jumped[-1]["body.y"] > 1.5 and waited[-1]["body.y"] < .3, "expected air and floor")
        require(all(row["scale"] == .75 and row["generation"] == 1 for row in jumped + waited),
                "lost application tuning")
        result[backend] = dict(jump_y=jumped[-1]["body.y"], wait_y=waited[-1]["body.y"],
                               tick=jumped[-1]["tick"], resume_from=resumed["resume_from"])

        # A second save in flight has nonzero velocity and must resume without another jump.
        flying = backend + "-air"
        mid = json.loads(call(*command, "--inputs", "jump.json", "--at", "9", "--output", flying))
        require(mid["saved_tick"] == 67 and read(flying + "/observations.json")[8]["body.vy"] > 6,
                "expected in-flight velocity")
        require(read(flying + "/replayed.json") == jumped[1:], "mid-flight rewind changed the trajectory")

        # Reject damaged bytes, then test the solver's own CRC with a valid outer digest.
        damaged = backend + "-damaged"
        shutil.copytree(folder / save, folder / damaged)
        data = folder / damaged / "solver.bin"
        raw = bytearray(data.read_bytes())
        raw[-1] ^= 1
        data.write_bytes(raw)
        call(*command, "--resume", damaged, "--output", "bad", error="changed save file")
        manifest = read(damaged + "/manifest.json")
        manifest["files_sha256"]["solver.bin"] = hashlib.sha256(raw).hexdigest()
        write(damaged + "/manifest.json", manifest)
        call(*command, "--resume", damaged, "--output", "bad", error="rejected saved world")
        manifest["identity"]["snapshot"] = "obsolete"
        write(damaged + "/manifest.json", manifest)
        call(*command, "--resume", damaged, "--output", "bad", error="incompatible save")
        require(not (folder / "bad").exists(), "rejected save produced output")
    call(*command, "--resume", "native-save", "--output", "bad", error="incompatible save")
    shutil.copytree(folder / "web", folder / "other")
    with (folder / "other/controls.js").open("a") as file:
        file.write("\n// different build\n")
    call("rewind", *project, "--build", "other", "--backend", "web", "--resume", "web-save",
         "--output", "bad", error="incompatible save")
    write("result.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new directory outside the SDK")
    parser.add_argument("--cli", type=Path, default=Path(__file__).resolve().with_name("bloodsport"))
    parser.add_argument("--kit", type=Path, help="trusted host source kit")
    args = parser.parse_args()
    exercise(args.cli.resolve(strict=True), args.output.resolve(), args.kit.resolve(strict=True) if args.kit else None)
