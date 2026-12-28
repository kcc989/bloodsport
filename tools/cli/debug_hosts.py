"""Exercise the public CLI from outside the SDK. Requires Chromium and Linux wgpu-native."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def run(cli, root):
    root.mkdir(parents=True)

    def call(*args, status=0):
        result = subprocess.run([cli, *args], cwd=root, text=True, capture_output=True, timeout=180)
        require(result.returncode == status, f"{args}: {result.stderr}")
        return json.loads(result.stdout) if result.stdout else result.stderr

    caps = call("describe")["diagnose"]["hosts"]
    config = call("new", "baseline", "--template", "graphics")
    require(caps["protocol"] == config["diagnosis"]["protocol"], "missing host registration")
    for name, factor in (("regression", "0.30"), ("rounding", "0.36001")):
        folder = root / name
        shutil.copytree(root / "baseline", folder)
        app = folder / "app/lib.blood"
        source = app.read_text()
        changed = source.replace("* 0.36\n", "* (if x > 400.0 { " + factor + " } else { 0.36 })\n")
        require(changed != source, "missing radius calculation")
        app.write_text(changed)
    commands = [dict(steps=1, move=[130, 160]), dict(steps=1, move=[320, 230]),
                dict(steps=1, move=[500, 210]), dict(steps=1)]
    (root / "commands.json").write_text(json.dumps(commands))
    def compare(name, folder, *flags, status=0):
        result = call("diagnose", "baseline", name, "--inputs", "commands.json", "--output", folder,
                      "--select", "frame", "--select", "x", "--select", "radius", *flags, status=status)
        out = root / folder
        manifest = json.loads((out / "manifest.json").read_bytes())
        for file, digest in manifest["files_sha256"].items():
            require(hashlib.sha256((out / file).read_bytes()).hexdigest() == digest, "bad artifact hash")
        report = json.loads((out / "report.json").read_bytes())
        require(report["match"] == result["match"] == (status == 0), "unexpected verdict")
        require(report["resume_from"] == 2 and report["checkpoint"]["verified_suffix"] == 2, "wrong checkpoint")
        require(json.loads((out / "inputs.json").read_bytes()) == commands, "inputs changed")
        if "pixels" in report:
            require(result["changed_pixels"] == report["pixels"]["metrics"]["exact_changes"]
                    and result["pixel_exact"] == report["pixels"]["exact"], "pixel summary differs")
        if status:
            first = report["first_divergence"]
            require(first["tick"] == 2 and first["stream"] == "radius", "wrong changed stream")
        return report

    bound = ["--tolerance", "radius=0.005"]
    failure = compare("regression", "failure", *bound, "--pixels", status=1)
    require(failure["pixels"]["metrics"]["interior_pixels"] > 10000, "missed broad render change")
    changed = call("inspect", "failure/candidate.json", "--stream", "radius", "--ticks", "2:2")
    require(abs(changed["value"] - 120) < .001, "expected smaller triangle")
    compare("rounding", "strict", status=1)
    compare("rounding", "bounded", *bound)
    shutil.copytree(root / "regression", root / "fixed")
    fixed = root / "fixed/app/lib.blood"
    fixed.write_text(fixed.read_text().replace("(if x > 400.0 { 0.30 } else { 0.36 })", "0.36"))
    success = compare("fixed", "repaired", "--pixels")
    require(failure["inputs_sha256"] == success["inputs_sha256"], "unrelated repair")
    require(failure["pixels"]["browser"]["rgba_sha256"] == success["pixels"]["browser"]["rgba_sha256"],
            "browser reference changed")
    print(json.dumps(dict(first=failure["first_divergence"], repaired=success["match"],
                          changed_pixels=[r["pixels"]["metrics"]["exact_changes"] for r in (failure, success)])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new directory outside the checkout")
    parser.add_argument("--cli", type=Path, default=Path(__file__).resolve().with_name("bloodsport"))
    args = parser.parse_args()
    run(args.cli.resolve(strict=True), args.output.resolve())
