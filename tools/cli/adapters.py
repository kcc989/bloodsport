"""Snapshot adapter transport. Only the caller can register an executable."""
import json
import os
import subprocess
import tempfile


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


def request_bytes(commands, start=0, prior=None):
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
    return payload


def execute_adapter(binary, app, commands, start=0, prior=None, observe=None, cwd=None, schema=None, evidence=None):
    env = os.environ.copy()
    env.pop("BLOODSPORT_PLAY_FRAMES", None)
    if evidence:
        env["BLOODSPORT_PLAY_FRAMES"] = str(evidence.resolve())
    payload = request_bytes(commands, start, prior)
    snapshot = prior["snapshot"] if start else None
    # File-backed stdin avoids a deadlock if the app emits before reading all commands.
    with tempfile.TemporaryFile() as request_file:
        request_file.write(payload)
        request_file.seek(0)
        with subprocess.Popen([binary.resolve(strict=True)], stdin=request_file, cwd=cwd, env=env,
                              stdout=subprocess.PIPE) as proc:
            try:
                result = read_trace(proc.stdout, app, commands, start, prior, snapshot, observe, schema)
                if proc.wait():
                    raise subprocess.CalledProcessError(proc.returncode, proc.args)
                return result
            except BaseException:
                proc.kill()
                raise


def read_step(step, i, schema, contract):
    checkpoint = step["checkpoint"]
    if (type(checkpoint["tick"]) is not int or checkpoint["tick"] != i
            or not all(valid_hash(checkpoint[k]) for k in ("input_hash", "state_hash"))):
        raise ValueError(f"invalid checkpoint at tick {i}")
    snapshot = step["snapshot"]
    validate_snapshot(snapshot)
    if schema and schema != snapshot["schema"]:
        raise ValueError(f"schema changed at tick {i}")
    sample = dict(checkpoint, snapshot=snapshot, streams=list(observations(step["streams"], i)))
    if contract:
        from scenarios import validate_tick
        validate_tick(contract, sample)
    return sample


def read_trace(lines, app, commands, start, prior, snapshot, observe, contract=None):
    first = lines.readline()
    if not first:
        raise ValueError("adapter rejected request")
    initial = json.loads(first)
    if not valid_hash(initial) or (start and initial != prior["state_hash"]):
        raise ValueError("restored state hash mismatch")
    ticks = []
    provenance = None
    schema = snapshot["schema"] if start else None
    for i, line in enumerate(lines, start):
        if i >= len(commands):
            raise ValueError("too many adapter ticks")
        step = json.loads(line)
        if "provenance" in step:
            provenance = step["provenance"]
            if i != start or type(provenance) is not dict or len(canonical(provenance)) > 16384:
                raise ValueError("expected bounded build metadata on the first step only")
        sample = read_step(step, i, schema, contract)
        ticks.append(sample)
        schema = sample["snapshot"]["schema"]
        if observe:
            for row in ticks[-1]["streams"]:
                observe(row)
    if len(ticks) != len(commands) - start:
        raise ValueError("incomplete adapter trace")
    result = dict(format=FORMAT, example=app, inputs=commands, ticks=ticks, initial=initial)
    if provenance is not None:
        result["provenance"] = provenance
    if contract:
        result["trace_schema"] = contract
    return result
