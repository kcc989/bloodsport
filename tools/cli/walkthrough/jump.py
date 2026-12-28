"""Run a source-kit physics edit and replay exercise in a fresh external directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

SDK = Path(__file__).resolve().parents[3]
CLI = SDK / "tools/cli/bloodsport"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exercise(root):
    require(not root.is_relative_to(SDK), "choose a new directory outside the checkout")
    root.mkdir(parents=True)
    started = time.monotonic()
    summary = dict(format="bloodsport.jump-workflow.1", status="running", commands=[], comparisons={})

    def save():
        summary["seconds"] = round(time.monotonic() - started, 3)
        (root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    def call(label, *argv, expected=0):
        summary["step"] = label
        save()
        start = time.monotonic()
        # Let diagnosis select its own temporary Cargo build directory.
        env = os.environ.copy()
        env.pop("CARGO_TARGET_DIR", None)
        with (root / (label + ".log")).open("w") as log:
            result = subprocess.run(argv, cwd=root, stdout=subprocess.PIPE, stderr=log, env=env, timeout=600)
        summary["commands"].append(dict(step=label, seconds=round(time.monotonic()-start, 3),
                                        exit=result.returncode, argv=list(map(str, argv))))
        save()
        require(result.returncode == expected, f"unexpected exit, see {label}.log")
        return result.stdout

    def compare(label, inputs, broken=False):
        raw = call(label, CLI, "diagnose", "reference", "working", "--inputs", inputs,
                   "--select", "tick", "--select", "y", "--tolerance", "y=0.005",
                   "--pixels", "--output", label, expected=int(broken))
        folder = root / label
        hashes = json.loads((folder / "manifest.json").read_bytes())["files_sha256"]
        for name in ("report.json", "inputs.json", "baseline.json", "candidate.json", "timeline.html",
                     "browser.png", "native.png", "diff.png", "observations.json"):
            require(digest(folder / name) == hashes[name], f"damaged {label}/{name}")
        report = json.loads((folder / "report.json").read_bytes())
        verdict = json.loads(raw)
        require(report["match"] == verdict["match"] == (not broken), "unexpected semantic result")
        require(report["resume_from"] == 5 and report["checkpoint"]["verified_suffix"] == 6,
                "expected replay from the Space command")
        require(json.loads((folder / "inputs.json").read_bytes()) == commands, "input log changed")
        summary["comparisons"][label] = dict(**verdict, inputs_sha256=report["inputs_sha256"],
            verified_suffix=report["checkpoint"]["verified_suffix"], report=label + "/report.json",
            manifest_sha256=digest(folder / "manifest.json"))
        return report

    try:
        call("pack", sys.executable, SDK / "scripts/sdk.py", "hosts.tar.gz", "--with-hosts")
        config = json.loads(call("install", CLI, "new", "reference", "--template", "physics",
                                 "--kit", "hosts.tar.gz"))
        summary["kit"] = config["kit"]
        shutil.copytree(root / "reference", root / "working")
        app = root / "working/app/scene.blood"
        original = app.read_text()
        require(original.count("0.0, 6.8, 0.0") == 1, "launch velocity definition changed")
        commands = [{"steps": 8}] * 5 + [{"steps": 4, "key": "Space"}] + [{"steps": 4}] * 5
        (root / "drive.json").write_text(json.dumps(commands, indent=2) + "\n")
        control = compare("control", "drive.json")
        app.write_text(original.replace("0.0, 6.8, 0.0", "0.0, 4.0, 0.0"))
        shutil.copyfile(app, root / "broken.blood")
        failure = compare("failure", "control/inputs.json", broken=True)
        first = failure["first_divergence"]
        require(first["tick"] == 5 and first["stream"] == "y", "wrong divergence")
        summary["jump_y"] = {side: json.loads(call("inspect-" + side, CLI, "inspect",
            f"failure/{side}.json", "--stream", "y", "--ticks", "5:5"))["value"]
            for side in ("baseline", "candidate")}
        require(summary["jump_y"]["candidate"] > summary["jump_y"]["baseline"] + .005,
                "expected a lower jump in canvas coordinates")
        app.write_text(original)
        repair = compare("repair", "failure/inputs.json")
        for other in (failure, repair):
            require(other["inputs_sha256"] == control["inputs_sha256"], "input digest changed")
            require(other["pixels"]["browser"]["rgba_sha256"] == control["pixels"]["browser"]["rgba_sha256"],
                    "browser reference changed")
        require(control["pixels"]["native"]["rgba_sha256"] == repair["pixels"]["native"]["rgba_sha256"]
                != failure["pixels"]["native"]["rgba_sha256"], "native repair frame mismatch")
        summary["status"] = "passed"
    except Exception as error:
        summary.update(status="failed", error=str(error))
    save()
    print(json.dumps(summary))
    return int(summary["status"] != "passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    try:
        sys.exit(exercise(parser.parse_args().output.resolve()))
    except (OSError, ValueError) as error:
        print(json.dumps(dict(format="bloodsport.jump-workflow.1", status="failed",
                              step="workspace", error=str(error))))
        sys.exit(1)
