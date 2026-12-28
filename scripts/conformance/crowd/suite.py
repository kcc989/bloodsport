"""Build Crossing once and compare the CPU-only and rendered 50-body runs."""
import argparse
import json
from math import ceil
from pathlib import Path
import platform
import subprocess
import sys

from build import build
from repeat import MODES
from run import PROFILES, compare, require, summarize


def p95_passes(samples):
    # Sum within a frame. The slowest frames may differ between passes.
    times = sorted(r["skin_ms"] + r["shadow_ms"] + r["color_ms"] for r in samples)
    return times[ceil(.95 * len(times)) - 1]


def table(folder, apple):
    def read(path):
        return json.loads((folder / path).read_text())

    cpu = read("cpu.json")
    run = read("measurement/comparison.json")
    require(cpu["build"] == run["build"] == read("project/build.json"), "mixed builds")
    pixels = max(n for row in run["pixels_from_scalar"].values() for n in row.values())
    backend = "Apple GPU" if apple else "SwiftShader software"
    lines = [
        "# Crossing · 50 bodies and 50 characters",
        "",
        f'{backend}, Chromium {run["browser"]}, {run["quality"]}, {run["count"]} measured frames per mode.',
        f'SDK `{run["build"]["revision"]}`. The four modes sent identical data to the GPU and ended with the same solver save.',
        f"Pixels that differ from scalar, at most: {pixels} in one capture.",
        "",
        "| Mode | Node CPU | Browser simulation | Encode and submit | GPU passes | Synchronized | Calls per tick |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode in MODES:
        data = read(f"measurement/{mode}/report.json")
        for key in ("build", "adapter", "browser", "quality", "state_sha256", "inputs_sha256", "warmup"):
            require(data[key] == run[key], "mixed reports for " + key)
        stats = summarize(data, run["count"], apple, run["quality"], mode)
        require(stats == run[mode], "stale summary")
        node = cpu["p95_ranges"][mode]["simulation_us"]["median"] / 1000
        sim = stats["simulation_ms"]["p95"]
        encode = stats["encode_submit_ms"]["p95"]
        gpu = p95_passes(data["samples"])
        sync = stats["synchronized_ms"]["p95"]
        calls = stats["solver_calls"]["max"]
        lines.append(f"| {mode} | {node:.3f} | {sim:.3f} | {encode:.3f} | {gpu:.3f} | {sync:.3f} | {calls} |")
    lines.extend([
        "",
        "Times are p95 milliseconds. Node shows the median of five independent CPU-only p95s.",
        "Simulation covers the step, body reads and pose work. GPU timing sums the three passes per frame.",
        "Synchronized time includes waiting for GPU timestamps. Timings overlap and cannot be added.",
        "This measures a synchronized workload, with no display cadence or input latency measurement.",
        "See each measurement directory for raw samples, allocation counters and pass timings.",
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--quality", choices=PROFILES, default="preview")
    parser.add_argument("--apple", action="store_true")
    args = parser.parse_args()
    if args.apple and (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        parser.error("Apple profile requires local arm64 macOS")
    folder = args.folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    project = folder / "project"
    here = Path(__file__).resolve().parent
    require(not any((folder / p).exists() for p in ("project", "cpu.json", "measurement", "summary.md")),
            "choose a fresh result directory")
    build(project)
    subprocess.run(["node", here / "verify.mjs", project], check=True, timeout=120)
    subprocess.run([sys.executable, here / "repeat.py", project, folder / "cpu.json"],
                   check=True, timeout=660)
    compare(project, 600 if args.apple else 12, args.apple, folder / "measurement", args.quality)
    result = table(folder, args.apple)
    with (folder / "summary.md").open("x") as summary:
        summary.write(result)
    print(result)
