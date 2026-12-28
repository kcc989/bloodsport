"""A local JSON-lines controller for an explicitly selected interactive player."""
import hashlib
from io import BytesIO
import json
import os
import select
import subprocess
import sys
import time

import adapters
import scenarios
import recordings
import timeline


def send(**data):
    print(adapters.canonical(data), flush=True)


def receive(proc):
    deadline = time.monotonic() + 45
    line = bytearray()
    while len(line) < 262144:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
            raise ValueError("player response timed out")
        chunk = os.read(proc.stdout.fileno(), 262144 - len(line))
        if not chunk:
            break
        line.extend(chunk)
        if b"\n" in chunk:
            if line.count(b"\n") == 1 and line.endswith(b"\n"):
                return bytes(line)
            break
    raise ValueError("expected one player response up to 256 KiB")


def frame_hash(image):
    from PIL import Image
    if image.is_symlink() or not image.is_file() or image.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("expected one bounded screenshot per action")
    data = image.read_bytes()
    with Image.open(BytesIO(data), formats=["PNG"]) as shot:
        if shot.width * shot.height > 16777216:
            raise ValueError("oversized PNG")
        shot.verify()
    return hashlib.sha256(data).hexdigest()


def capture(proc, app, schema, actions, folder, condition, sequence, args):
    requests = []
    frames = {}
    wire = receive(proc)
    if not adapters.valid_hash(json.loads(wire)):
        raise ValueError("invalid player handshake")
    inputs, expected = [], []
    trace = last = None
    send(event="ready", protocol="bloodsport.record.1", actions=list(actions), limit=64, schema=schema["id"])
    if sequence:
        from PIL import Image
        Image.init()
    origin = time.monotonic_ns()
    while len(inputs) < (args.frames or 64):
        if sequence:
            line = adapters.canonical(dict(input=sequence[1 if inputs else 0]))
        else:
            line = sys.stdin.buffer.readline(65537)
        if not line:
            break
        if len(line) > 65536:
            raise ValueError("request exceeds 64 KiB")
        request = json.loads(line)
        if request == {"op": "finish"}:
            break
        if request == {"op": "get"}:
            send(event="latest", sample=last)
            continue
        if type(request) is dict and set(request) == {"op", "tick"} and request["op"] == "snapshot":
            index = request["tick"]
            if type(index) is not int or not 0 <= index < len(inputs):
                raise ValueError("expected an already recorded tick")
            send(event="snapshot", tick=index, snapshot=trace["ticks"][index]["snapshot"])
            continue
        if (type(request) is not dict or set(request) - {"expect"} != {"input"}
                or type(request["input"]) is not str or request["input"] not in actions
                or type(request.get("expect", [])) is not list):
            raise ValueError("expected a registered input, get or finish")
        action = request["input"]
        i = len(inputs)
        inputs.append(action)
        rules = actions[action] + request.get("expect", [])
        if len(rules) > 64:
            raise ValueError("expected up to 64 checks per input")
        for rule in rules:
            if type(rule) is not dict or "tick" in rule:
                raise ValueError("session assigns assertion ticks")
            scenarios.validate_assertion(dict(rule, tick=i), {"inputs": inputs}, schema)
            expected.append(dict(rule, tick=i))
        if sequence:
            remaining = origin + i * 10**9 // args.fps - time.monotonic_ns()
            if remaining > 0:
                time.sleep(remaining / 1e9)
        start = time.monotonic_ns()
        proc.stdin.write(adapters.canonical(action).encode() + b"\n")
        proc.stdin.flush()
        response = receive(proc)
        requests.append((start-origin, time.monotonic_ns()-origin))
        if i == 0:
            trace = adapters.read_trace(BytesIO(wire + response), app, inputs, 0, None, None, None, schema)
        else:
            step = json.loads(response)
            if "provenance" in step:
                raise ValueError("expected build metadata on first response only")
            previous = trace["ticks"][-1]["snapshot"]["schema"]
            trace["ticks"].append(adapters.read_step(step, i, previous, schema))
        sample = trace["ticks"][-1]
        image = folder / f"{i:04d}.png"
        frames[image] = frame_hash(image)
        checks = scenarios.evaluate(dict(inputs=inputs, expect=expected[-len(rules):]), schema, trace)
        last = dict(tick=i, action=action, observations=sample["streams"], checks=checks,
                    state_hash=sample["state_hash"], frame=image.name,
                    frame_sha256=frames[image])
        if condition is not None:
            last["breakpoint"] = recordings.matches(trace, i, condition)
        send(event="sample", sample=last)
        if last.get("breakpoint"):
            break
    if trace is None:
        raise ValueError("session ended without inputs")
    return trace, dict(inputs=inputs, expect=expected), frames, requests


def run(args, reserved):
    config = json.loads(args.suite.read_bytes())
    app, schema, actions = config["name"], config["trace_schema"], config["record_actions"]
    scenarios.validate_schema(schema)
    if (not isinstance(app, str) or app in reserved or not app or not args.name.strip()
            or type(actions) is not dict or not 1 <= len(actions) <= 64):
        raise ValueError("expected application and registered actions")
    for name, rules in actions.items():
        if (not name or len(name) > 64 or type(rules) is not list or not 1 <= len(rules) <= 64):
            raise ValueError("register 1..64 expectations per named action")
        for rule in rules:
            if type(rule) is not dict or "tick" in rule:
                raise ValueError("session assigns assertion ticks")
            scenarios.validate_assertion(dict(rule, tick=0), {"inputs": [name]}, schema)
    rule = recordings.condition(args.breakpoint, schema)
    sequence = None
    if args.frames is not None or args.fps is not None or args.require_cadence:
        if args.frames is None or not 1 <= args.frames <= 64 or args.fps is None:
            raise ValueError("use --fps with --frames 1..64")
        sequence = config.get("record_sequence", {}).get(str(args.fps))
        if (type(sequence) is not list or len(sequence) != 2
                or any(type(action) is not str or action not in actions for action in sequence)):
            raise ValueError("no registered sequence for this rate")
    binary = args.adapter.resolve(strict=True)
    identity = hashlib.sha256(binary.read_bytes()).hexdigest()
    args.output.mkdir(parents=True)
    env = dict(os.environ, BLOODSPORT_PLAY_FRAMES=str(args.output.resolve()))
    with subprocess.Popen([binary, "--interactive"], env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            trace, case, frames, requests = capture(proc, app, schema, actions, args.output,
                                                     rule, sequence, args)
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        if proc.returncode or proc.stdout.read(1):
            raise ValueError("player did not finish cleanly")
    if hashlib.sha256(binary.read_bytes()).hexdigest() != identity:
        raise ValueError("player changed during recording")
    for image, digest in frames.items():
        if frame_hash(image) != digest:
            raise ValueError("player changed a recorded frame")
    trace.update(adapter_sha256=identity, scenario=args.name)
    suite = dict(name=app, trace_schema=schema, scenarios={args.name: case})
    checks = scenarios.evaluate(case, schema, trace)
    timeline.write(args.output, trace, suite, checks)
    failed = [check for check in checks if not check["pass"]]
    if failed:
        row = failed[0]
        error = f"{args.name}: {row['stream']} mismatch at tick {row['tick']}"
        details = dict(scenario=args.name, error=error, adapter_sha256=identity)
        (args.output / "failure.json").write_text(adapters.canonical(details) + "\n")
    summary = dict(inputs=len(case["inputs"]), assertions=len(checks), failures=len(failed))
    if rule is not None:
        final = len(trace["ticks"]) - 1
        hit = final if recordings.matches(trace, final, rule) else None
        summary["breakpoint_tick"] = hit
        (args.output / "breakpoint.json").write_text(adapters.canonical(dict(rule=rule, tick=hit)) + "\n")
    if sequence:
        import film
        summary["sequence"] = film.write(args.output, requests, trace, args.fps, args.frames)
    send(event="finished", **summary)
    if args.require_cadence and not summary["sequence"]["all_slots_met"]:
        return 1
    return int(bool(failed))
