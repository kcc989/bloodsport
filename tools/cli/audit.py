"""Bounded public invariant suites for browser hosts and `--runtime`. Others are in Blood. Evidence selects registered inputs by name only."""
from base64 import b64decode, b64encode
from itertools import combinations
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys

import adapters
import diagnostics
from adapters import canonical
from diagnose import digest, write
import host_diagnosis
import lifecycle
import native_host
import parity
import portable
import projects
import scenarios
import timeline

FORMAT = "bloodsport.audit.1"


def contract(config):
    spec = config.get("audit")
    if (type(spec) is not dict or spec.get("protocol") != FORMAT or len(canonical(spec)) > 65536
            or spec.keys() - {"protocol", "inputs", "seed_field", "invariants", "phases", "subphases"}):
        raise ValueError("expected an audit registration")
    if "phases" in spec:
        labels = spec["phases"]
        if (config["protocol"] != portable.PROTOCOL or type(labels) is not dict or not labels
                or labels.keys() - {"input", "step"}
                or any(type(v) is not str or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,47}", v)
                       for v in labels.values()) or len(set(labels.values())) != len(labels)):
            raise ValueError("expected unique public labels for controlled input or step phases")
    if "subphases" in spec:
        spans = spec["subphases"]
        if ("step" not in spec.get("phases", {}) or type(spans) is not list or not 1 <= len(spans) <= 8):
            raise ValueError("expected 1..8 ordered subphases under a registered step")
        seen = set(spec["phases"].values())
        for span in spans:
            if (type(span) is not dict or set(span) != {"label", "kind"}
                    or span["kind"] not in ("work", "wait") or type(span["label"]) is not str
                    or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,47}", span["label"])
                    or span["label"] in seen):
                raise ValueError("expected distinct public work or wait labels")
            seen.add(span["label"])
    for table in (spec["inputs"], spec["invariants"]):
        if (type(table) is not dict or not 1 <= len(table) <= 32
                or any(not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", key) for key in table)):
            raise ValueError("expected 1..32 named inputs and invariants")
    if config["protocol"] == portable.PROTOCOL:
        import rewind
        schema = host_diagnosis.registration(config)["trace_schema"]
        rewind.validate(list(spec["inputs"].values()))
        if "seed_field" in spec or (not config["solver"] and any(
                c["steps"] != 1 or "key" in c for c in spec["inputs"].values())):
            raise ValueError("invalid controlled host inputs")
    elif config["protocol"] == adapters.FORMAT:
        schema = config["trace_schema"]
        if "seed_field" in spec:
            field = spec["seed_field"]
            if (not re.fullmatch(r"[A-Za-z_]\w{0,63}", field)
                    or any(type(c) is not dict or field in c for c in spec["inputs"].values())):
                raise ValueError("seed_field must be a new input field")
    else:
        raise ValueError("expected a v2 or controlled project")
    for rule in spec["invariants"].values():
        if type(rule) is not dict or "tick" in rule:
            raise ValueError("invariants apply to every step")
        scenarios.validate_assertion(dict(rule, tick=0), dict(inputs=[0]), schema)
        field = schema["streams"][rule["stream"]]
        kind = field["type"]
        if (not field.get("per_tick") or ("within" in rule and kind not in ("number", "integer"))
                or "values" in rule and (len(rule["values"]) != 1
                or type(rule["values"][0]) not in scenarios.TYPES[kind])):
            raise ValueError("expected typed per-tick invariant")
    return schema, parity.sha([config["name"], config["protocol"], config["entry"],
                               config.get("input_schema"), config.get("diagnosis"), schema, spec])


def generate(spec, seed, steps):
    names = sorted(spec["inputs"])
    return [names[int(parity.sha([FORMAT, seed, i]), 16) % len(names)] for i in range(steps)]


class Observations(lifecycle.Progress):
    def __init__(self, app, commands):
        super().__init__(app.timeout_ms, app.backend)
        host = app.config["explorer"]
        self.frame, self.tick = host["frame"], host["tick"]
        self.fields = {k: app.schema["streams"][k]["type"] for k in app.selected}
        self.fields[self.frame] = self.fields[self.tick] = "integer"
        self.observe = app.observe
        self.application = app
        self.commands = commands
        self.elapsed = 0

    def confirm(self, index, row):
        if (index >= len(self.commands) or type(row) is not dict or row.keys() != self.fields.keys()
                or any(type(row[k]) not in scenarios.TYPES[t] for k, t in self.fields.items())):
            self.fail("malformed_stream")
        self.elapsed += self.commands[index]["steps"]
        if row[self.frame] != index + 1 or row[self.tick] != self.elapsed:
            self.fail("malformed_stream")
        self.last = index
        for name, value in row.items():
            self.observe(dict(tick=index, stream=name, value=value))


class App:
    def __init__(self, source, tmp, backend, timeout_ms=None):
        self.timeout_ms = timeout_ms or (20000 if backend == "web" else 3000)
        tmp.mkdir()
        self.folder = projects.isolate(source, tmp)
        self.config = projects.registration(self.folder)
        with diagnostics.schema_errors():
            self.schema, self.key = contract(self.config)
        self.spec = self.config["audit"]
        self.rules = self.spec["invariants"]
        self.selected = sorted({rule["stream"] for rule in self.rules.values()})
        self.public = None
        self.profile = None
        self.backend = backend
        self.portable = self.config["protocol"] == portable.PROTOCOL
        self.build = tmp / "build"
        if self.portable:
            portable.build(self.folder, self.config, self.build, native=backend == "native")
        else:
            if backend != "native":
                raise ValueError("web audits require a controlled host")
            self.build.mkdir()
            subprocess.run(["blood", "build", self.config["entry"], "-o", self.build / "program"],
                           cwd=self.folder, stdout=sys.stderr, check=True)
        driver = native_host.PROGRAM if self.portable else adapters.__file__
        if backend == "web":
            import explorer
            driver = explorer.__file__
        files = {p.relative_to(self.build).as_posix(): digest(p)
                 for p in self.build.rglob("*") if p.is_file()}
        self.info = dict(backend=backend, driver_sha256=digest(Path(driver)), files=files)

    def observe(self, observation):
        if self.public is not None and observation["stream"] in self.selected:
            index = observation["tick"]
            self.public.setdefault(index, {})[observation["stream"]] = parity.sha(observation["value"])

    def sample(self, commands):
        if not self.portable:
            trace = adapters.execute_adapter(self.build / "program", self.config["name"], commands, 0, None,
                                             observe=self.observe if self.public is not None else None,
                                             cwd=self.folder, schema=self.config["trace_schema"],
                                             timeout_ms=self.timeout_ms, limit=16 << 20)
            return [dict(tick=row["tick"], streams=[s for s in row["streams"] if s["stream"] in self.selected])
                    for row in trace["ticks"]]
        monitor = Observations(self, commands)
        if self.backend == "web":
            import rewind
            self.actions_ns = None
            self.info.pop("browser", None)
            self.info.pop("renderer", None)
            # Apply the registered suite's bounds here. Keep host progress and browser errors fatal.
            config = dict(self.config, explorer=dict(self.config["explorer"], ranges={}))
            from playwright.async_api import Error
            try:
                data = rewind.serve(self.build, config, commands, None, None, monitor)
            except Error as err:
                raise ValueError("controlled browser unavailable") from err
            self.info.update(browser=data["browser"], renderer=data.get("renderer"))
            rows = data["rows"]
        else:
            size = [576, 220] if self.config["solver"] else [640, 400]
            req = dict(library=str(self.build / ("lib" + self.config["module"] + ".so")),
                       abi=self.config["explorer"]["native"], commands=commands,
                       markers=self.profile["markers"] if self.profile else 0,
                       profile=self.profile is not None, observe=list(monitor.fields), surfaces=[size]*len(commands))
            rows = []
            driver = [native_host.PROGRAM, "--host", "--rows"]
            with lifecycle.trial(driver, canonical(req).encode(), self.build, monitor, limit=262144) as lines:
                for i, line in enumerate(lines):
                    row = json.loads(line)
                    if self.profile is not None:
                        if type(row) is not list or len(row) != 4 or i >= self.profile["limit"]:
                            monitor.fail("malformed_stream")
                        row, dispatch, step, marks = row
                        self.profile["samples"].append(dict(index=i, input_ns=dispatch,
                                                            step_roundtrip_ns=step, marks=marks))
                    monitor.confirm(i, row)
                    rows.append(row)
                if len(rows) != len(commands):
                    monitor.fail("malformed_stream")
        return [dict(tick=i, streams=[dict(stream=k, value=row[k], tick=i, kind="event")
                                     for k in self.selected]) for i, row in enumerate(rows)]

    def run(self, seed, names, public=None):
        self.public = public
        if len(names) > self.config.get("max_inputs", 32):
            raise ValueError("suite exceeds app limit")
        commands = [self.spec["inputs"][key] for key in names]
        if "seed_field" in self.spec:
            commands = [{**c, self.spec["seed_field"]: seed} for c in commands]
        try:
            ticks = self.sample(commands)
        except lifecycle.Failure as err:
            diagnostics.note(err.reason, "Audit trial failed.", **err.details, seed=seed, input_count=len(names))
            raise
        schema = dict(streams={k: self.schema["streams"][k] for k in self.selected})
        if len(ticks) != len(names) or len(canonical(ticks)) > 262144:
            raise ValueError("incomplete or oversized public observations")
        for tick in ticks:
            scenarios.validate_tick(schema, tick)
        trace = dict(example=self.config["name"], scenario=f"seed-{seed}", inputs=names, ticks=ticks)
        labels = sorted(self.rules)
        case = dict(inputs=names, expect=[dict(self.rules[k], tick=i)
                    for i in range(len(names)) for k in labels])
        checks = scenarios.evaluate(case, schema, trace)
        failed = {}
        for i, check in enumerate(checks):
            if not check["pass"]:
                failed.setdefault(labels[i % len(labels)], check)
        return dict(trace=trace, failures=failed, first=next(iter(failed), None)), case, checks


def validate_seed(seed):
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("expected unsigned 64-bit seed")


def fingerprints(row, selected):
    """One SHA-256 per invariant stream, sorted by name within each input."""
    result = []
    for tick in row["trace"]["ticks"]:
        values = {item["stream"]: [index, item["value"]] for index, item in enumerate(tick["streams"])}
        data = b"".join(bytes.fromhex(parity.sha(values[name])) for name in selected)
        result.append(b64encode(data).decode("ascii"))
    return result


def first_change(saved, row, selected):
    # Older v1 cases only have a single digest. Never guess a divergent tick.
    if "frames" not in saved:
        return {}
    for tick, (before, after) in enumerate(zip(saved["frames"], fingerprints(row, selected), strict=True)):
        if before != after:
            left, right = b64decode(before), b64decode(after)
            changed = [name for i, name in enumerate(selected)
                       if left[32*i:32*i+32] != right[32*i:32*i+32]]
            return dict(tick=tick, streams=changed, source_index=saved["indices"][tick])
    return {}


def load(path, app):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("expected a regular bounded failure file")
    envelope = json.loads(path.read_bytes())
    case = envelope["case"]
    keys = {"format", "contract", "seed", "steps", "indices", "inputs", "invariant", "result_sha256"}
    if (type(case) is not dict or set(case) not in (keys, keys | {"frames"}) or set(envelope) != {"case", "sha256"}
            or parity.sha(case) != envelope["sha256"] or case["format"] != FORMAT):
        raise ValueError("corrupt failure case")
    if case["contract"] != app.key:
        raise diagnostics.failure("stale_schema", "stale invariant or schema registration")
    seed, steps, indices = case["seed"], case["steps"], case["indices"]
    validate_seed(seed)
    if (type(steps) is not int or not 1 <= steps <= 32 or type(indices) is not list
            or not 1 <= len(indices) <= steps or any(type(i) is not int or not 0 <= i < steps for i in indices)
            or indices != sorted(set(indices)) or case["invariant"] not in app.rules
            or not re.fullmatch("[0-9a-f]{64}", case["result_sha256"])):
        raise ValueError("invalid reduced case")
    full = generate(app.spec, seed, steps)
    if [full[i] for i in indices] != case["inputs"]:
        raise ValueError("inputs differ from seeded selection")
    if "frames" in case:
        frames = case["frames"]
        if type(frames) is not list or len(frames) != len(indices):
            raise ValueError("invalid failure frame count")
        for frame in frames:
            if type(frame) is not str:
                raise ValueError("invalid failure frame")
            raw = b64decode(frame, validate=True)
            if len(raw) != 32 * len(app.selected) or b64encode(raw).decode("ascii") != frame:
                raise ValueError("invalid failure frame dimensions")
    return case


def reduce(app, reference, seed, names, failure, budget):
    label = failure["first"]
    size = failure["failures"][label]["tick"] + 1

    def accepts(indices):
        trial = [names[i] for i in indices]
        return (app.run(seed, trial)[0]["first"] == label
                and (not reference or not reference.run(seed, trial)[0]["failures"]))
    return minimize(size, budget, accepts)


def minimize(size, budget, accepts):
    attempts = 0
    # Enumerate increasing lengths, then ascending source indices. Never try empty input.
    for length in range(1, size):
        for indices in combinations(range(size), length):
            if attempts == budget:
                return list(range(size)), attempts, False
            attempts += 1
            if accepts(indices):
                return list(indices), attempts, True
    return list(range(size)), attempts, True


def record(folder, result):
    folder.mkdir()
    row, case, checks = result
    timeline.write(folder, row["trace"], case, checks)
    write(folder / "failures.json", row["failures"])


def run(args, tmp):
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new audit output")
    replay = args.replay or args.recheck
    if replay and any(x is not None for x in [args.seed, args.steps, args.budget]):
        raise ValueError("the recorded case supplies its own inputs")
    steps = 8 if args.steps is None else args.steps
    budget = 8 if args.budget is None else args.budget
    seeds = args.seed or [0]
    for seed in seeds:
        validate_seed(seed)
    if (not 1 <= steps <= 32 or not 0 <= budget <= 64 or len(set(seeds)) != len(seeds)
            or len(seeds) > 8 or len(seeds)*budget > (16 if args.backend == "web" else 128)):
        raise ValueError("invalid suite limits or duplicate seed")
    if args.runtime and args.against:
        import runtime_pair
        return runtime_pair.run(args, tmp, seeds)
    if args.profile_phases or any(x is not None for x in (args.actions, args.pin, args.timing_ms)):
        raise ValueError("--actions, --pin, --profile-phases and --timing-ms require --runtime --against")
    if args.runtime:
        import runtime_case
        return runtime_case.run(args, tmp, seeds, steps, budget)
    if args.retries is not None:
        raise ValueError("--retries requires --runtime")
    app = App(args.project, tmp / "candidate", args.backend, args.timeout_ms)
    ref = App(args.against, tmp / "reference", args.backend, args.timeout_ms) if args.against else None
    if ref and ref.key != app.key:
        raise ValueError("incompatible reference contract")
    saved = load(replay, app) if replay else None
    if saved:
        seeds, steps = [saved["seed"]], saved["steps"]
    out = tmp / "evidence"
    out.mkdir()
    report = dict(format=FORMAT, contract=app.key, steps=steps, budget=0 if replay else budget,
                  candidate=app.info, reference=ref.info if ref else None, results=[])
    first_failure = None
    for seed in seeds:
        folder = out / str(seed)
        folder.mkdir()
        names = saved["inputs"] if saved else generate(app.spec, seed, steps)
        trial = app.run(seed, names)
        row = trial[0]
        record(folder / "candidate", trial)
        status = "failed" if row["first"] else "passed"
        summary = dict(seed=seed, failed=list(row["failures"]), first=row["first"],
                       inputs=names, public_sha256=parity.sha(row))
        if row["first"]:
            summary["first_tick"] = row["failures"][row["first"]]["tick"]
        if ref:
            baseline = ref.run(seed, names)
            record(folder / "reference", baseline)
            summary.update(reference_failed=list(baseline[0]["failures"]))
            if baseline[0]["first"]:
                status = "reference_failed"
            elif row["first"]:
                status = "regression"
        if saved:
            exact = parity.sha(row) == saved["result_sha256"] and row["first"] == saved["invariant"]
            difference = first_change(saved, row, app.selected)
            if exact and difference:
                raise ValueError("inconsistent failure frame fingerprints")
            if args.replay and not exact:
                raise diagnostics.failure("replay_diverged", "recorded public failure did not reproduce",
                                          seed=seed, case=replay.absolute(), invariant=saved["invariant"],
                                          observed=row["first"], **difference)
            summary.update(exact_failure=exact, previous=saved["invariant"])
        elif status in ("failed", "regression"):
            indices, attempts, minimal = reduce(app, ref, seed, names, row, budget)
            reduced = [names[i] for i in indices]
            proof = app.run(seed, reduced)
            if (proof[0]["first"] != row["first"] or canonical(proof[0]) != canonical(app.run(seed, reduced)[0])
                    or ref and ref.run(seed, reduced)[0]["failures"]):
                raise ValueError("unstable reduced failure")
            record(folder / "reduced", proof)
            case = dict(format=FORMAT, contract=app.key, seed=seed, steps=steps, indices=indices,
                        inputs=reduced, invariant=row["first"], result_sha256=parity.sha(proof[0]),
                        frames=fingerprints(proof[0], app.selected))
            write(folder / "failure.json", dict(case=case, sha256=parity.sha(case)))
            summary.update(attempts=attempts, minimal_in_prefix=minimal, reduced=reduced)
        summary.update(status=status)
        report["results"].append(summary)
        if first_failure is None and status != "passed":
            reference = status == "reference_failed"
            failed = baseline[0] if reference else row
            case_path = None if reference else replay or args.output / str(seed) / "failure.json"
            check = failed["failures"][failed["first"]]
            first_failure = dict(seed=seed, status=status, invariant=failed["first"], tick=check["tick"],
                                 streams=[check["stream"]], rule=check["rule"],
                                 case=case_path.absolute() if case_path else None)
    report["invariants"] = {}
    for label in sorted(app.rules):
        counts = dict(failed_seeds=[r["seed"] for r in report["results"] if label in r["failed"]])
        if ref:
            counts["reference_failed_seeds"] = [r["seed"] for r in report["results"]
                                                if label in r["reference_failed"]]
        report["invariants"][label] = counts
    write(out / "report.json", report)
    shutil.copytree(out, args.output)
    print(canonical(report))
    if first_failure is None:
        return 0
    diagnostics.note("invariant_failed", "Inspect the failing invariant in the audit timeline.",
                     report=(args.output / "report.json").absolute(), **first_failure)
    return 1
