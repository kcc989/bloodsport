"""Bounded whole-command deletion for reproducible native assertion failures."""
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import adapters
import scenarios
import timeline

LIMIT = 32 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def equal(a, b):
    return adapters.canonical(a) == adapters.canonical(b)


def search(size, pinned, budget, accept):
    """Try the pinned command alone, then progressively smaller chunks."""
    keep = list(range(size))
    attempts = []
    seen = set()
    width = size
    while width and len(attempts) < budget:
        changed = False
        for start in range(0, len(keep), width):
            removed = [i for i in keep[start:start+width] if i != pinned]
            if not removed:
                continue
            trial = [i for i in keep if i not in removed]
            if tuple(trial) in seen:
                continue
            seen.add(tuple(trial))
            accepted = accept(trial)
            attempts.append(dict(removed=removed, accepted=accepted))
            if accepted:
                keep = trial
                changed = True
                break
            if len(attempts) == budget:
                break
        if not changed:
            width //= 2
        else:
            width = min(width, len(keep))
        if len(keep) == 1:
            break
    return keep, attempts


def command(args):
    if not 1 <= args.attempts <= 64 or not 1 <= args.timeout_ms <= 10000:
        raise ValueError("expected 1..64 attempts and 1..10000 ms timeout")
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new output folder")
    sources = {}

    def load(name):
        path = args.bundle / (name + ".json")
        if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
            raise ValueError("expected regular failure files up to 32 MiB each")
        raw = path.read_bytes()
        sources[path.name] = digest(raw)
        return json.loads(raw)

    config, saved, checks, failure = map(load, ("case", "trace", "checks", "failure"))
    binary = args.adapter.resolve(strict=True)
    identity = digest(binary.read_bytes())
    if identity != saved["adapter_sha256"] or identity != failure["adapter_sha256"]:
        raise ValueError("adapter digest differs from recorded failure")
    name, schema, scenario = config["name"], config["trace_schema"], failure["scenario"]
    scenarios.validate_schema(schema)
    case = scenarios.select(config, scenario)
    if len(case["inputs"]) > 256 or len(case["expect"]) > 4096:
        raise ValueError("expected up to 256 commands and 4096 assertions")
    env = os.environ.copy()
    env.pop("BLOODSPORT_PLAY_FRAMES", None)

    def execute(inputs):
        with tempfile.TemporaryFile() as output:
            subprocess.run([binary], input=adapters.request_bytes(inputs), stdout=output, env=env,
                           check=True, timeout=args.timeout_ms / 1000)
            if output.tell() > LIMIT:
                raise ValueError("adapter response exceeds 32 MiB")
            output.seek(0)
            result = adapters.read_trace(output, name, inputs, 0, None, None, None, schema)
        result.update(scenario=scenario, adapter_sha256=identity)
        return result

    original = execute(case["inputs"])
    if not equal(original, saved):
        raise ValueError("original trace did not replay exactly")
    expected = scenarios.evaluate(case, schema, original)
    if not equal(expected, checks["assertions"]):
        raise ValueError("stored assertion results disagree with replay")
    failed = [i for i, row in enumerate(expected) if not row["pass"]]
    if not failed:
        raise ValueError("expected a failing assertion")
    first = expected[failed[0]]
    if failure["error"] != f"{scenario}: {first['stream']} mismatch at tick {first['tick']}":
        raise ValueError("stored failure summary disagrees with replay")
    target = min(failed, key=lambda i: expected[i]["tick"])
    pinned = expected[target]["tick"]

    def project(indices):
        positions = {old: new for new, old in enumerate(indices)}
        rules = [dict(rule, tick=positions[rule["tick"]]) for rule in case["expect"]
                 if rule["tick"] in positions]
        return dict(inputs=[case["inputs"][i] for i in indices], expect=rules)

    def matches(indices, trace):
        if not equal(trace.get("provenance"), original.get("provenance")):
            return False
        # The selected mismatch must have exactly the same observations, including
        # the policy audit. The only permitted difference in these rows is tick.
        now = indices.index(pinned)
        rows = [dict(row, tick=now) for row in original["ticks"][pinned]["streams"]]
        if not equal(rows, trace["ticks"][now]["streams"]):
            return False
        actual = scenarios.evaluate(project(indices), schema, trace)
        retained = [row for row in expected if row["tick"] in indices]
        return all(a["pass"] == b["pass"] and (a["pass"] or equal(a["actual"], b["actual"]))
                   for a, b in zip(actual, retained, strict=True))

    def accept(indices):
        return matches(indices, execute(project(indices)["inputs"]))

    indices, attempts = search(len(case["inputs"]), pinned, args.attempts, accept)
    reduced = project(indices)
    result = execute(reduced["inputs"])
    if not matches(indices, result) or not equal(result, execute(reduced["inputs"])):
        raise ValueError("reduced failure did not repeat exactly")
    if digest(binary.read_bytes()) != identity:
        raise ValueError("adapter changed during reduction")
    suite = dict(name=name, trace_schema=schema, scenarios={scenario: reduced})
    outcomes = scenarios.evaluate(reduced, schema, result)
    first = next(row for row in outcomes if not row["pass"])
    error = f"{scenario}: {first['stream']} mismatch at tick {first['tick']}"
    details = dict(scenario=scenario, error=error, adapter_sha256=identity)
    report = dict(format="bloodsport.reduction.1", source_sha256=sources, adapter_sha256=identity,
                  source_length=len(case["inputs"]), kept=indices, target=expected[target],
                  reduced_tick=indices.index(pinned), attempts=attempts, budget=args.attempts,
                  timeout_ms=args.timeout_ms, final_runs=2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir()
        timeline.write(folder, result, suite, outcomes)
        (folder / "failure.json").write_text(adapters.canonical(details) + "\n")
        report["output_sha256"] = {p.name: digest(p.read_bytes()) for p in sorted(folder.iterdir())}
        (folder / "reduction.json").write_text(adapters.canonical(report) + "\n")
        folder.rename(args.output)
    print(json.dumps(dict(kept=indices, attempts=len(attempts), source_tick=pinned,
                          reduced_tick=indices.index(pinned), reproduced=True)))
