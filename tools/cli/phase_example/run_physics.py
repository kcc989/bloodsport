"""Exercise the public paired CLI on an external kit and retain all comparison evidence."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import physics


def compare(root, backend):
    reports = []
    for project in ("candidate", "repaired"):
        output = root / (backend + "-" + project)
        command = [physics.CLI, "audit", "--runtime", "--against", root / "reference",
                   "--project", root / project, "--backend", backend, "--profile-phases",
                   "--timing-ms", "50", "--output", output]
        if not reports:
            command.extend(["--actions", root / "drive.json"])
        else:
            prior = root / (backend + "-candidate")
            command.extend(["--actions", prior / "actions.json", "--pin", prior / "receipt.json"])
        run = subprocess.run(command, stdout=subprocess.DEVNULL, timeout=900)
        if run.returncode != (0 if reports else 1):
            raise RuntimeError(f"unexpected {backend} comparison exit {run.returncode}, inspect {output}")
        data = json.loads((output / "report.json").read_bytes())
        result = data["results"]["reference"]
        if (result != data["results"]["candidate"] or result["reason"] != "passed"
                or len(result["frames"]) != len(physics.DRIVE)):
            raise ValueError("public behavior differs")
        reports.append(data)
    broken, fixed = reports
    slow = [(s["tick"], s["phase"], s["paired_median_delta_ns"]) for s in broken["profile"]["samples"]
            if s["boundary"] == "subphase" and s["status"] == "slower"]
    if (broken["status"] != "performance_only" or [s[:2] for s in slow] != [(5, "sense")]
            or fixed["results"] != broken["results"] or fixed["status"] != "matched"
            or any(s["status"] != "within_margin" for s in fixed["profile"]["samples"]
                   if s["boundary"] == "subphase")):
        raise ValueError(f"inconclusive {backend} result, inspect both reports")
    return dict(sense_delta_ns=slow[0][2], repaired_subphases="within_margin",
                reference_result=fixed["binding"]["reference_result"], overall_timing=fixed["profile"]["status"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--web", action="store_true", help="also compare in Chromium")
    args = parser.parse_args()
    root = args.output.resolve()
    physics.create(root, args.kit.resolve())
    shutil.copytree(root / "reference", root / "repaired")
    # Reuse Rust dependency objects within this one trusted experiment only.
    os.environ["CARGO_BUILD_BUILD_DIR"] = str(root / "dependencies")
    native = root / "native-library"
    subprocess.run([sys.executable, root / "reference/build.py", "--target", "native",
                    "--test", "--output", native], check=True, stdout=sys.stderr, timeout=900)
    with (root / "cost.json").open("x") as out:
        subprocess.run([sys.executable, Path(__file__).with_name("cost.py"), native],
                       stdout=out, check=True, timeout=60)
    cost = json.loads((root / "cost.json").read_bytes())
    summary = dict(native_marker_delta_ns_per_frame=cost["median_delta_ns_per_frame"],
                   native=compare(root, "native"))
    if args.web:
        summary["web"] = compare(root, "web")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
