"""Create an external queue, introduce a deadline regression, replay it and repair it."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

CLI = Path(__file__).resolve().with_name("bloodsport")


def check(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def call(root, *args, status=0, error=None):
    p = subprocess.run([CLI, *args], text=True, cwd=root, capture_output=True, timeout=240)
    check(p.returncode == status, f"{args}: {p.stderr}")
    if error:
        check(error in p.stderr, p.stderr)
    elif args[0] in ("audit", "new"):
        return json.loads(p.stdout)


def exercise(root):
    root.mkdir(parents=True)
    config = call(root, "new", "reference", "--template", "observable")
    path = root / "reference/app/main.blood"
    source = path.read_text().replace("    advance: u64", "    seed: u64\n    advance: u64")
    source = source.replace("Command { advance:", "Command { seed: 0, advance:")
    source = source.replace("        let streams = [", """        let overdue: i64 = 0
        for deadline in queue.deadlines {
            if deadline <= queue.now { overdue += 1 }
        }
        let streams = [
            bs_inspector.counter("jobs.overdue", tick, overdue),""")
    path.write_text(source)
    config["name"] = "deadline-lab"
    config["trace_schema"]["id"] = "deadline.public.1"
    config["trace_schema"]["streams"]["jobs.overdue"] = dict(kind="counter", type="integer", per_tick=True)
    for key in ("reload", "fuzz", "scenarios", "input_schema"):
        config.pop(key, None)
    for cmd in config["inputs"]:
        cmd["seed"] = 0
    config["audit"] = dict(protocol="bloodsport.audit.1", seed_field="seed",
        inputs=dict(idle=dict(advance=0, delays=[]), enqueue=dict(advance=0, delays=[1]),
                    flush=dict(advance=1, delays=[])),
        invariants=dict(deadline=dict(stream="jobs.overdue", values=[0]),
                        capacity=dict(stream="queue.pending", within=[0, 32])))
    (root / "reference/bloodsport.json").write_text(json.dumps(config, indent=2))
    shutil.copytree(root / "reference", root / "candidate")
    candidate = root / "candidate/app/main.blood"
    bug = source.replace("if due <= queue.now { released.push(due) }",
                         "if due < queue.now || (cmd.seed % 2 == 1 && due == queue.now) { released.push(due) }")
    check(bug != source, "deadline fixture changed")
    candidate.write_text(bug)
    for command in ("check", "test"):
        call(root, command, "--project", "reference", "--isolated")
    cmd = ("audit", "--project", "candidate")
    suite = ("--against", "reference", "--seed", "1", "--seed", "2", "--seed", "3", "--budget", "24")
    before = call(root, *cmd, *suite, "--output", "before", status=1)
    check([r["status"] for r in before["results"]] == ["passed", "regression", "passed"], before)
    failed = before["results"][1]
    check(failed["minimal_in_prefix"] and failed["reduced"] == ["enqueue", "flush"], failed)
    limited = call(root, *cmd, "--seed", "2", "--budget", "1", "--output", "limited", status=1)
    partial = limited["results"][0]
    check(not partial["minimal_in_prefix"] and partial["attempts"] == 1 and
          partial["reduced"] == failed["inputs"][:5], partial)
    case = "before/2/failure.json"
    replay = call(root, *cmd, "--replay", case, "--output", "replay", status=1)
    check(replay["results"][0]["exact_failure"], replay)
    for file in ("trace.json", "checks.json", "failures.json"):
        check((root / "before/2/reduced" / file).read_bytes() == (root / "replay/2/candidate" / file).read_bytes(),
              f"changed replay {file}")
    candidate.write_text(source)
    call(root, "test", "--project", "candidate", "--isolated")
    repaired = call(root, *cmd, "--recheck", case, "--output", "repaired")
    after = call(root, *cmd, *suite, "--output", "after")
    check([r["inputs"] for r in before["results"]] == [r["inputs"] for r in after["results"]], after)
    print(json.dumps(dict(regression=failed, replay=replay["results"][0],
                          repaired=repaired["results"][0]["status"], suite=[r["status"] for r in after["results"]])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    exercise(parser.parse_args().output.resolve())
