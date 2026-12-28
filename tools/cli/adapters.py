"""Snapshot adapter transport. Only the caller can register an executable."""
import json
import subprocess


FORMAT = "bloodsport.headless.v2"
DEMO = [
    {"advance": 1, "delays": [2, 12, 1]},
    {"advance": 3, "delays": []},
    {"advance": 0, "delays": [0, 6]},
    {"advance": 8, "delays": []},
]


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def valid_hash(value):
    return (isinstance(value, dict) and set(value) == {"hi", "lo"}
            and all(type(n) is int and 0 <= n < 2**64 for n in value.values()))


def validate_snapshot(value):
    if (not isinstance(value, dict) or not isinstance(value["schema"], str)
            or not value["schema"] or not isinstance(value["payload"], str)):
        raise ValueError("invalid snapshot")
    canonical(json.loads(value["payload"]))


def observations(rows, tick):
    if not isinstance(rows, list):
        raise ValueError("expected observation array")
    for row in rows:
        if (type(row["tick"]) is not int or row["tick"] != tick
                or not isinstance(row["stream"], str) or not row["stream"]
                or row["kind"] not in ("counter", "span", "event")):
            raise ValueError(f"invalid observation at tick {tick}")
        value = json.loads(row["payload"])
        canonical(value)
        if row["kind"] == "counter" and type(value) is not int:
            raise ValueError("invalid counter")
        if row["kind"] == "span" and not (
                type(value["start"]) is int and type(value["end"]) is int
                and 0 <= value["start"] <= value["end"]):
            raise ValueError("invalid interval")
        yield dict(stream=row["stream"], tick=tick, kind=row["kind"], value=value)


def execute_adapter(binary, app, commands, start=0, prior=None):
    if type(commands) is not list or not 1 <= len(commands) <= 100_000:
        raise ValueError("expected 1..100000 commands")
    previous = {"lo": 0, "hi": 0}
    snapshot = None
    if start:
        snapshot = prior["snapshot"]
        validate_snapshot(snapshot)
        previous = prior["input_hash"]
        if (prior["tick"] != start - 1 or not valid_hash(previous)
                or not valid_hash(prior["state_hash"])):
            raise ValueError("invalid resume checkpoint")
    request = dict(start=start, previous=previous, snapshot=snapshot,
                   commands=[canonical(c) for c in commands[start:]])
    payload = canonical(request).encode()
    if len(payload) > 16 * 1024 * 1024:
        raise ValueError("adapter request exceeds 16 MiB")
    output = subprocess.check_output([binary.resolve(strict=True)], input=payload)
    lines = output.splitlines()
    if len(lines) != 1 + len(commands) - start:
        raise ValueError("adapter rejected request or returned an incomplete trace")
    initial = json.loads(lines[0])
    if not valid_hash(initial) or (start and initial != prior["state_hash"]):
        raise ValueError("restored state hash mismatch")
    ticks = []
    schema = snapshot["schema"] if start else None
    for i, line in enumerate(lines[1:], start):
        step = json.loads(line)
        checkpoint = step["checkpoint"]
        if (type(checkpoint["tick"]) is not int or checkpoint["tick"] != i
                or not all(valid_hash(checkpoint[k]) for k in ("input_hash", "state_hash"))):
            raise ValueError(f"invalid checkpoint at tick {i}")
        snapshot = step["snapshot"]
        validate_snapshot(snapshot)
        if schema and schema != snapshot["schema"]:
            raise ValueError(f"schema changed at tick {i}")
        schema = snapshot["schema"]
        ticks.append(dict(checkpoint, snapshot=snapshot,
                          streams=list(observations(step["streams"], i))))
    return dict(format=FORMAT, example=app, inputs=commands, ticks=ticks, initial=initial)
