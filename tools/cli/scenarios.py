"""Optional application-declared stream contracts and reproducible input cases."""
import adapters
import diagnostics
import hashlib
import json
from pathlib import Path
import tempfile

import timeline

QUEUE_SCHEMA = {
    "id": "queue.observations.v1",
    "streams": {
        "queue.pending": {"kind": "counter", "type": "integer", "per_tick": True},
        "queue.released": {"kind": "event", "type": "array", "per_tick": True},
        "queue.interval": {"kind": "span", "type": "object", "per_tick": True},
    },
}
QUEUE_CASES = {
    "deadlines": {
        "inputs": [{"advance": 2, "delays": [0, 2, 3]}, {"advance": 1, "delays": []}],
        "expect": [
            {"tick": 0, "stream": "queue.pending", "values": [1]},
            {"tick": 0, "stream": "queue.released", "values": [[0, 2]]},
            {"tick": 1, "stream": "queue.released", "values": [[3]]},
            {"tick": 1, "stream": "queue.interval", "values": [{"start": 2, "end": 3}]},
        ],
    },
}
TYPES = {"integer": (int,), "number": (int, float), "boolean": (bool,),
         "string": (str,), "array": (list,), "object": (dict,), "null": (type(None),)}


def validate_schema(schema):
    if (type(schema) is not dict or not isinstance(schema.get("id"), str)
            or not schema["id"] or not schema.get("streams")):
        raise ValueError("expected a named trace schema with registered streams")
    if type(schema["streams"]) is not dict:
        raise ValueError("expected a stream map")
    for name, rule in schema["streams"].items():
        if (not name or type(rule) is not dict or rule.get("kind") not in ("counter", "event", "span")
                or type(rule.get("type")) is not str or rule["type"] not in TYPES
                or type(rule.get("per_tick", False)) is not bool
                or rule["kind"] == "counter" and rule["type"] != "integer"
                or rule["kind"] == "span" and rule["type"] != "object"):
            raise ValueError(f"invalid registration for stream {name}")


def validate_tick(schema, tick):
    seen = set()
    for row in tick["streams"]:
        name = row["stream"]
        rule = schema["streams"].get(name)
        if (not rule or row["kind"] != rule["kind"] or type(row["value"]) not in TYPES[rule["type"]]
                or rule.get("per_tick") and name in seen):
            raise ValueError(f"invalid stream {name} at tick {tick['tick']}")
        seen.add(name)
    for name, rule in schema["streams"].items():
        if rule.get("per_tick") and name not in seen:
            raise ValueError(f"missing stream {name} at tick {tick['tick']}")


def select(config, name):
    case = config.get("scenarios", {}).get(name)
    if not case or not isinstance(case["expect"], list) or not case["expect"]:
        raise ValueError("expected a registered scenario with assertions")
    if not isinstance(case["inputs"], list) or not 1 <= len(case["inputs"]) <= 100000:
        raise ValueError("invalid scenario commands")
    return case


def validate_assertion(row, case, contract):
    if (not isinstance(row, dict) or set(row) not in ({"tick", "stream", "values"}, {"tick", "stream", "within"})
            or type(row["tick"]) is not int or not 0 <= row["tick"] < len(case["inputs"])
            or row["stream"] not in contract["streams"]):
        raise ValueError("invalid scenario assertion")
    if "within" in row:
        bounds = row["within"]
        if (not isinstance(bounds, list) or len(bounds) != 2
                or not all(type(x) in (int, float) for x in bounds)
                or bounds[0] > bounds[1]):
            raise ValueError("invalid assertion range")
    elif not isinstance(row["values"], list):
        raise ValueError("expected ordered assertion values")
    adapters.canonical(row)


def evaluate(case, contract, trace):
    checks = []
    for row in case["expect"]:
        validate_assertion(row, case, contract)
        i, stream = row["tick"], row["stream"]
        actual = [obs["value"] for obs in trace["ticks"][i]["streams"] if obs["stream"] == stream]
        rule = "within" if "within" in row else "values"
        expected = row[rule]
        if rule == "within":
            ok = (len(actual) == 1 and type(actual[0]) in (int, float)
                  and expected[0] <= actual[0] <= expected[1])
        else:
            ok = adapters.canonical(actual) == adapters.canonical(expected)
        checks.append({"tick":i, "stream":stream, "rule":rule,
                       "expected":expected, "actual":actual, "pass":ok})
    return checks


def check(config, name, trace):
    case = select(config, name)
    return summarize(name, trace, evaluate(case, config["trace_schema"], trace))


def summarize(name, trace, checks):
    for row in checks:
        if not row["pass"]:
            message = f"{name}: {row['stream']} mismatch at tick {row['tick']}"
            raise diagnostics.failure("scenario_failed", message, scenario=name, stream=row["stream"],
                                      tick=row["tick"], rule=row["rule"])
    return dict(scenario=name, ticks=len(trace["ticks"]), assertions=len(checks),
                final_state=trace["ticks"][-1]["state_hash"])


def play(args, reserved):
    """The caller selects an executable. A suite supplies data only."""
    config = json.loads(args.suite.read_bytes())
    name = config["name"]
    if not isinstance(name, str) or not name or name in reserved:
        raise ValueError("use a distinct application name")
    contract = config["trace_schema"]
    validate_schema(contract)
    case = select(config, args.scenario)
    if args.assertions:
        extra = json.loads(args.assertions.read_bytes())
        if not isinstance(extra, list) or not extra:
            raise ValueError("expected an additional assertion list")
        case["expect"].extend(extra)
    run_case(config, args.scenario, args.adapter, args.record, args.on_failure, args.evidence)


def validate_count(config, commands):
    limit = config.get("max_inputs", 100000)
    if type(commands) is not list or not 1 <= len(commands) <= limit:
        raise ValueError(f"expected 1..{limit} inputs")


def run_case(config, scenario, binary, record, on_failure, evidence=None, cwd=None):
    name = config["name"]
    contract = config["trace_schema"]
    case = select(config, scenario)
    for row in case["expect"]:
        validate_assertion(row, case, contract)
    validate_count(config, case["inputs"])
    paths = [p.resolve() for p in (record, on_failure, evidence) if p]
    if any(p.exists() or any(q in p.parents for q in paths) for p in paths) or len(set(paths)) != len(paths):
        raise ValueError("choose new, disjoint output paths")
    if evidence:
        if len(case["inputs"]) > 64:
            raise ValueError("play evidence is bounded to 64 input actions")
        evidence.mkdir(parents=True)
    trace = adapters.execute_adapter(binary, name, case["inputs"], schema=contract,
                                     evidence=evidence, cwd=cwd)
    trace["scenario"] = scenario
    trace["adapter_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
    suite = dict(name=name, trace_schema=contract, scenarios={scenario: case})
    if "indexed_frame" in config:
        trace["indexed_frame"] = config["indexed_frame"]
    checks = evaluate(case, contract, trace)
    def write_evidence(folder):
        image_stream = None
        if "indexed_frame" in config:
            import indexed
            image_stream = indexed.capture(folder, trace, config["indexed_frame"])
            suite["indexed_frame"] = config["indexed_frame"]
        timeline.write(folder, trace, suite, checks, image_stream=image_stream)

    if evidence:
        write_evidence(evidence)
    if record:
        with record.open("x") as f:
            json.dump(trace, f)
    try:
        result = summarize(scenario, trace, checks)
    except ValueError as error:
        if on_failure:
            target = on_failure.resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
                folder = Path(tmp) / "failure"
                folder.mkdir()
                write_evidence(folder)
                (folder / "failure.json").write_text(adapters.canonical(
                    dict(scenario=scenario, error=str(error), adapter_sha256=trace["adapter_sha256"])))
                folder.rename(target)
        raise
    print(json.dumps(result))


def draft(args, reserved):
    """Turn selected observations into reviewable checks without executing an adapter."""
    import recordings
    raw = args.trace.read_bytes()
    trace = json.loads(raw)
    ticks = recordings.ticks(trace)
    name = trace["example"]
    if (trace["format"] != adapters.FORMAT or not isinstance(name, str) or not name
            or name in reserved or not args.name.strip()):
        raise ValueError("expected a named v2 application and scenario")
    schema = trace.get("trace_schema")
    if not isinstance(schema, dict):
        raise ValueError("scenario generation requires a registered trace schema")
    validate_schema(schema)
    count = len(ticks) if args.through is None else args.through + 1
    if not 1 <= count <= len(ticks):
        raise ValueError("expected a final input index within the trace")
    if len(set(args.stream)) != len(args.stream) or not set(args.stream) <= schema["streams"].keys():
        raise ValueError("select unique registered streams")
    if count * len(args.stream) > 100000:
        raise ValueError("select at most 100000 checks using --through or fewer streams")
    checks = []
    for i, tick in enumerate(ticks[:count]):
        validate_tick(schema, tick)
        selected = {key: [] for key in args.stream}
        for row in tick["streams"]:
            if type(row["tick"]) is not int or row["tick"] != i:
                raise ValueError(f"observation tick mismatch at input {i}")
            if row["stream"] in selected:
                selected[row["stream"]].append(row["value"])
        checks.extend(dict(tick=i, stream=key, values=values) for key, values in selected.items())
    case = dict(inputs=trace["inputs"][:count], expect=checks)
    # Preserve the validation contract for all emitted streams, excluding unrelated metadata.
    contract = dict(id=schema["id"], streams={
        key: {field: rule[field] for field in ("kind", "type", "per_tick") if field in rule}
        for key, rule in schema["streams"].items()})
    draft = dict(name=name, trace_schema=contract, scenarios={args.name: case})
    data = json.dumps(draft, indent=2, allow_nan=False) + "\n"
    with args.output.open("x") as file:
        file.write(data)
    print(json.dumps(dict(name=args.name, inputs=count, assertions=len(checks),
                          source_sha256=hashlib.sha256(raw).hexdigest(), output=str(args.output))))
