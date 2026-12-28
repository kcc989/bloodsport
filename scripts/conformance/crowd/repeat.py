"""Repeat the CPU comparison in fresh processes and retain every summary."""
import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

MODES = ("scalar", "spatial", "bulk", "vectors")
FIELDS = ("step_us", "read_us", "pose_us", "simulation_us")


def combine(runs, modes=MODES):
    """Show run-to-run spread, without pooling unlike workloads or discarding outliers."""
    first = runs[0]
    shared = {key: value for key, value in first.items() if key not in modes}
    samples = []
    for run in runs:
        if shared != {key: value for key, value in run.items() if key not in modes}:
            raise ValueError("inputs, environment or final state changed")
        samples.append({mode: run[mode] for mode in modes})
    ranges = {}
    for mode in modes:
        ranges[mode] = {}
        for field in FIELDS:
            values = [sample[mode][field]["p95"] for sample in samples]
            ranges[mode][field] = dict(low=min(values), median=median(values), high=max(values))
    return dict(**shared, p95_ranges=ranges, runs=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("use a new output path")
    reports = []
    with TemporaryDirectory() as tmp:
        for i in range(5):
            path = Path(tmp) / f"run-{i}.json"
            subprocess.run(["node", Path(__file__).with_name("paired.mjs"), args.project, path],
                           check=True, timeout=120, stdout=subprocess.DEVNULL)
            reports.append(json.loads(path.read_text()))
    report = combine(reports)
    with args.output.open("x") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
    print(json.dumps(report["p95_ranges"], indent=2))
