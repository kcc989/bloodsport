"""Run Afterglow's own early jump three times on a private working copy."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import time

import numpy as np
from PIL import Image
from record import record, write

CLI = Path(__file__).resolve().parents[1] / "bloodsport"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def exercise(source, root):
    require(not root.is_relative_to(source), "place the lab outside the source app")
    root.mkdir(parents=True)
    app = root / "working"
    app.mkdir()
    for name in ("workspace.blood", "check.py", "rebuild.py", "sources.sha256", "capture.c"):
        shutil.copyfile(source / name, app / name)
    for name in ("app", "web", "sdk"):
        shutil.copytree(source / name, app / name)
    scene = app / "app/motion.blood"
    original = scene.read_text()
    speed = "x:0.8,y:if jump"
    require(original.count(speed) == 1, "unexpected launch rule")
    results = {}
    receipts = {}
    for label in ("control", "failure", "repair"):
        start = time.monotonic()
        scene.write_text(original.replace(speed, "x:if jump {0.2} else {0.8},y:if jump")
                         if label == "failure" else original)
        receipts[label] = record(app, root / label)["files_sha256"]
        results[label] = dict(seconds=round(time.monotonic()-start, 3))
        if label == "control":
            continue
        broken = label == "failure"
        for stream, tick in (("x", 12), ("impact_sha256", 44)):
            output = label + "-" + stream
            result = subprocess.run([CLI, "diagnose", "--recorded", "control/record.json",
                label + "/record.json", "--inputs", "control/inputs.json", "--select", stream,
                "--output", output], cwd=root, stdout=subprocess.PIPE, timeout=30)
            require(result.returncode == int(broken), f"unexpected diagnosis status for {output}")
            verdict = json.loads(result.stdout)
            require(verdict["match"] == (not broken) and
                    (not broken or verdict["first_divergence"]["tick"] == tick), f"wrong {output} verdict")
            results[label][stream] = verdict["first_divergence"]
        for name in ("motion.bin", "impact.f32"):
            require((receipts[label][name] != receipts["control"][name]) == broken, f"unexpected {name}")
        for host in ("native", "browser"):
            name = host + "-1.png"
            with Image.open(root / "control" / name) as a, Image.open(root / label / name) as b:
                count = int(np.any(np.asarray(a) != np.asarray(b), axis=2).sum())
            require((count > 0) == broken, f"unexpected {host} frame")
            results[label][host + "_changed_pixels_at_28"] = count
    write(root / "summary.json", results)
    print(json.dumps(results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    exercise(args.studio.resolve(strict=True), args.output.resolve())
