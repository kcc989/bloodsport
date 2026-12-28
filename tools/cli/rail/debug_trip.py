"""A black-box developer exercise. Create a new project and keep both versions."""
import argparse
import difflib
import json
from pathlib import Path
import shutil
import subprocess


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(cli, output):
    output.mkdir(parents=True)
    log = []

    def call(*args, failure=None):
        result = subprocess.run([cli, *args], cwd=output, text=True, capture_output=True, timeout=120)
        log.append(dict(argv=list(args), exit=result.returncode))
        (output / "commands.json").write_text(json.dumps(log, indent=2) + "\n")
        require(result.returncode == (1 if failure else 0), f"{args}: {result.stderr}")
        if failure:
            require(failure in result.stderr, result.stderr)
        return result.stdout

    def save(name, value):
        (output / name).write_text(json.dumps(value, indent=2) + "\n")

    api = json.loads(call("api", "--search", "bs_clock.advance", "--limit", "1"))
    require(api["symbols"][0]["name"] == "bs_clock.advance", "missing fixed-step clock")
    save("discovery.json", api)
    config = json.loads(call("new", "bug", "--template", "rail"))
    app = json.loads(call("api", "--workspace", "bug", "--package", "rail", "--symbol", "rail.advance"))
    world = Path(app["symbols"][0]["file"])
    require(world == Path("app/world.blood"), "unexpected application source")
    save("advance.json", app)

    # A new rule for Harbour Line. Both directions must stop before crossing
    # the boundary between 5 and 6. First try incorrectly tests the same block.
    config["name"] = "harbour-line"
    route = [dict(elapsed_ms=ms, green=green) for ms, green in
             [(400, True), (400, True), (400, True), (400, True), (300, False), (100, True)]]
    config["inputs"] = route
    config["scenarios"]["inbound"] = dict(inputs=route, expect=[
        dict(tick=3, stream="train.block", values=[8]),
        dict(tick=4, stream="train.returning", values=[True]),
        dict(tick=4, stream="train.block", values=[6]),
        dict(tick=4, stream="signal.waits", values=[1]),
        dict(tick=5, stream="train.block", values=[5])])
    save("bug/bloodsport.json", config)
    path = output / "bug" / world
    source = path.read_text().replace("Red blocks departure from block 5.",
                                      "Red blocks crossing the boundary between blocks 5 and 6.")
    bad = source.replace("world.block == 5 && !world.returning", "world.block == 5")
    require(bad != source, "template no longer contains the outbound rule")
    path.write_text(bad)
    project = ("--project", "bug", "--isolated")
    call("check", *project)
    call("test", *project)
    call("test", *project, "--scenario", "crossing")
    call("test", *project, "--scenario", "inbound", "--on-failure", "before",
         failure="train.block mismatch at tick 4")
    trace = "before/trace.json"
    select = ("--select", "train.block", "--select", "signal.waits")
    rows = call("inspect", trace, "--timeline", "--ticks", "3:5", *select)
    save("window.json", [json.loads(line) for line in rows.splitlines()])
    call("inspect", trace, "--timeline", "--select", "missing", failure="unknown registered stream")
    rule = json.dumps(dict(stream="train.returning", values=[True]))
    stop = json.loads(call("inspect", trace, "--ticks", "4:5", "--breakpoint", rule, *select))
    save("stop.json", stop)
    require(stop["tick"] == 4 and json.loads(stop["snapshot"]["payload"])["block"] == 5
            and [s["stream"] for s in stop["streams"]] == ["train.block", "signal.waits"],
            "expected an inbound overshoot at input 4")
    call("replay", trace, *project)
    call("replay", trace, *project, "--from-tick", "4")
    shutil.copytree(output / "bug", output / "fixed")
    fixed = bad.replace("if world.block == 5 && !input.green {", """let stop = if world.returning { 6u64 } else { 5u64 }
            if world.block == stop && !input.green {""")
    require(fixed != bad, "missing repair site")
    (output / "fixed" / world).write_text(fixed)
    (output / "repair.diff").write_text("".join(difflib.unified_diff(
        bad.splitlines(True), fixed.splitlines(True), "bug/" + str(world), "fixed/" + str(world))))
    project = ("--project", "fixed", "--isolated")
    call("check", *project)
    call("test", *project)
    call("test", *project, "--scenario", "crossing")
    call("replay", trace, *project, failure="state_hash mismatch at tick 4")
    report = json.loads(call("test", *project, "--scenario", "inbound", "--evidence", "after"))
    call("replay", "after/trace.json", *project)
    call("replay", "after/trace.json", *project, "--from-tick", "4")
    before, after = [json.loads((output / case / "trace.json").read_bytes()) for case in ("before", "after")]
    require(before["inputs"] == after["inputs"] == route, "scenario inputs changed")
    require(before["ticks"][:4] == after["ticks"][:4], "changed before the red signal")
    require([t["input_hash"] for t in before["ticks"]] == [t["input_hash"] for t in after["ticks"]],
            "input hash chain changed")
    require((output / "before/case.json").read_bytes() == (output / "after/case.json").read_bytes(),
            "assertions changed")
    require((output / "before/0004.png").read_bytes() != (output / "after/0004.png").read_bytes(),
            "missing visual change")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new directory outside the SDK")
    parser.add_argument("--cli", type=Path, default=Path(__file__).resolve().parents[1] / "bloodsport")
    args = parser.parse_args()
    run(args.cli.resolve(strict=True), args.output.resolve())
