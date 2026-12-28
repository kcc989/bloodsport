"""Optional application-declared stream contracts and reproducible input cases."""
import adapters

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
    if not isinstance(schema["id"], str) or not schema["id"] or not schema["streams"]:
        raise ValueError("expected a named trace schema with registered streams")
    if type(schema["streams"]) is not dict:
        raise ValueError("expected a stream map")
    for name, rule in schema["streams"].items():
        if (not name or rule["kind"] not in ("counter", "event", "span")
                or rule["type"] not in TYPES or type(rule.get("per_tick", False)) is not bool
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


def check(config, name, trace):
    case = select(config, name)
    for expected in case["expect"]:
        i, stream = expected["tick"], expected["stream"]
        if type(i) is not int or not 0 <= i < len(trace["ticks"]):
            raise ValueError("assertion tick out of range")
        if stream not in config["trace_schema"]["streams"]:
            raise ValueError("assertion references an unregistered stream")
        actual = [row["value"] for row in trace["ticks"][i]["streams"] if row["stream"] == stream]
        if adapters.canonical(actual) != adapters.canonical(expected["values"]):
            raise ValueError(f"{name}: {stream} mismatch at tick {i}")
    return dict(scenario=name, ticks=len(trace["ticks"]), assertions=len(case["expect"]),
                final_state=trace["ticks"][-1]["state_hash"])


def play(args, reserved):
    """The caller selects an executable. A suite supplies data only."""
    import hashlib
    import json
    import tempfile
    from pathlib import Path

    config = json.loads(args.suite.read_bytes())
    name = config["name"]
    if not isinstance(name, str) or not name or name in reserved:
        raise ValueError("use a distinct application name")
    contract = config["trace_schema"]
    validate_schema(contract)
    case = select(config, args.scenario)
    for row in case["expect"]:
        if (type(row["tick"]) is not int or not 0 <= row["tick"] < len(case["inputs"])
                or row["stream"] not in contract["streams"] or type(row["values"]) is not list):
            raise ValueError("invalid scenario assertion")
    if args.record and args.on_failure and args.record.resolve() == args.on_failure.resolve():
        raise ValueError("recording and failure directory must be distinct")
    if any(path and path.exists() for path in (args.record, args.on_failure)):
        raise ValueError("choose new recording and failure paths")
    trace = adapters.execute_adapter(args.adapter, name, case["inputs"], schema=contract)
    trace["scenario"] = args.scenario
    trace["adapter_sha256"] = hashlib.sha256(args.adapter.read_bytes()).hexdigest()
    if args.record:
        with args.record.open("x") as f:
            json.dump(trace, f)
    try:
        result = check(config, args.scenario, trace)
    except ValueError as error:
        if args.on_failure:
            target = args.on_failure.resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
                folder = Path(tmp) / "failure"
                folder.mkdir()
                (folder / "trace.json").write_text(adapters.canonical(trace))
                (folder / "case.json").write_text(adapters.canonical(
                    dict(name=name, trace_schema=contract, scenarios={args.scenario: case})))
                (folder / "failure.json").write_text(adapters.canonical(
                    dict(scenario=args.scenario, error=str(error), adapter_sha256=trace["adapter_sha256"])))
                folder.rename(target)
        raise
    print(json.dumps(result))
