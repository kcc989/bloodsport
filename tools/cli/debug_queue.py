"""Standalone regression exercise. Invoke only the public CLI, retaining the proof."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(cli, root):
    root.mkdir(parents=True)

    def call(*args, status=0):
        result = subprocess.run([cli, *args], cwd=root, text=True, capture_output=True, timeout=120)
        check(result.returncode == status, f"{args}: {result.stdout} {result.stderr}")
        return result.stderr if status and not result.stdout else result.stdout

    def read(name):
        return json.loads((root / name).read_bytes())

    caps = json.loads(call("describe"))["diagnose"]
    config = json.loads(call("new", "original", "--template", "observable"))
    check(config["protocol"] == caps["project_protocol"], "unsupported adapter protocol")
    stream = "queue.released"
    schema = json.loads(call("schema", "observation", "--project", "original"))
    check(any(o["properties"]["stream"]["const"] == stream for o in schema["oneOf"]), "missing event")
    commands = [dict(advance=1, delays=[6, 4]), dict(advance=2, delays=[]),
                dict(advance=4, delays=[]), dict(advance=1, delays=[1])]
    (root / "drive.json").write_text(json.dumps(commands))
    # Change the serialized queue layout and drop unrelated tuning registrations.
    source = (root / "original/app/main.blood").read_text()
    port = source.replace("dispatch.v1", "dispatch.v2").replace("deadlines", "pending_times")
    broken = port.replace("released.push(due)", "released.push(queue.now)")
    check(source != port and port != broken, "update exercise for changed template")
    for name, text in (("regression", broken), ("repaired", port)):
        folder = root / name
        shutil.copytree(root / "original", folder)
        (folder / "app/main.blood").write_text(text)
        updated = {k: v for k, v in config.items() if k != "reload"}
        updated["isolated_sources"] = [p for p in config["isolated_sources"] if p != "content.json"]
        (folder / "bloodsport.json").write_text(json.dumps(updated, indent=2))
        call("test", "--project", name, "--isolated")

    def compare(a, b, folder, *names, status=0):
        flags = [arg for name in names for arg in ("--select", name)]
        summary = json.loads(call("diagnose", a, b, "--output", folder,
                                  "--inputs", "drive.json", *flags, status=status))
        report = read(folder + "/report.json")
        check(report["format"] == caps["format"] and all(report[k] == v for k, v in summary.items()),
              "summary does not match stored report")
        check(read(folder + "/inputs.json") == commands, "changed stimulus")
        check(hashlib.sha256((root / folder / "inputs.json").read_bytes()).hexdigest() == report["inputs_sha256"],
              "input digest")
        for label, app in (("baseline", a), ("candidate", b)):
            info = report["builds"][label]
            trace = root / folder / (label + ".json")
            check(hashlib.sha256(trace.read_bytes()).hexdigest() == info["trace_sha256"], "trace digest")
            for path, digest in info["sources_sha256"].items():
                check(hashlib.sha256((root / app / path).read_bytes()).hexdigest() == digest, "source digest")
            call("replay", str(trace), "--project", app, "--isolated", "--from-tick", str(report["resume_from"]))
        return report

    counts = compare("original", "regression", "count-only", "queue.pending")
    check(counts["match"], "the pending counts should match")
    report = compare("original", "regression", "failure", "queue.pending", stream, status=1)
    check(report["first_divergence"] == dict(tick=2, stream=stream,
          difference=dict(path=[0, 0], baseline=6, candidate=7)), "wrong divergence")
    check(all(b["checkpoint_tick"] == 1 and b["verified_suffix"] == 2 for b in report["builds"].values()),
          "expected both checkpoints after tick 1")
    fixed = compare("original", "repaired", "success", "queue.pending", stream, "queue.interval")
    check(fixed["match"] and len({b["snapshot_schema"] for b in fixed["builds"].values()}) == 2,
          "expected matching streams across two snapshot versions")
    before = read("failure/candidate.json")["ticks"]
    after = read("success/candidate.json")["ticks"]
    check(all(a["snapshot"] == b["snapshot"] for a, b in zip(before, after, strict=True)),
          "event regression should be invisible in snapshots")
    call("test", "--project", "repaired", "--isolated", "--scenario", "deadlines")
    print(json.dumps(report["first_divergence"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new folder outside the SDK checkout")
    parser.add_argument("--cli", type=Path, default=Path(__file__).resolve().with_name("bloodsport"))
    args = parser.parse_args()
    run(args.cli.resolve(strict=True), args.output.resolve())
