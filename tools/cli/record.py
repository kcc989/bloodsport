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
import public_objects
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


def pipeline(proc, commands, depth, fps, origin):
    """Pace writes independently of ordered receipts, never exceeding the window."""
    sent = []
    pending = bytearray()
    for index in range(len(commands)):
        while b"\n" not in pending:
            now = time.monotonic_ns() - origin
            timeout = 45 - (now - sent[index]) / 1e9 if index < len(sent) else 45
            if timeout <= 0:
                raise ValueError("player response timed out")
            if len(sent) < min(index + depth, len(commands)):
                delay = (len(sent) * 10**9 // fps - now) / 1e9 if fps else 0
                if delay <= 0:
                    sent.append(now)
                    proc.stdin.write(adapters.canonical(commands[len(sent)-1]).encode() + b"\n")
                    proc.stdin.flush()
                    continue
                timeout = min(timeout, delay)
            if select.select([proc.stdout], [], [], timeout)[0]:
                data = os.read(proc.stdout.fileno(), 65536)
                if not data or len(pending) + len(data) > 327680:
                    raise ValueError("incomplete or oversized pipeline response")
                pending.extend(data)
        line, _, pending = pending.partition(b"\n")
        if len(line) >= 262144 or index >= len(sent):
            raise ValueError("unexpected pipeline response")
        if index + 1 == len(commands) and pending:
            raise ValueError("excess pipeline output")
        yield bytes(line) + b"\n", (sent[index], time.monotonic_ns() - origin)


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
    objects, presets = public_objects.registration(schema, actions)
    options = dict(objects=objects, presets=presets if args.allow_tuning else {}) if objects else {}
    send(event="ready", protocol="bloodsport.record.1", actions=[a for a in actions if a not in presets],
         limit=64, schema=schema["id"], **options)
    queries = 0
    if sequence:
        from PIL import Image
        Image.init()
    origin = time.monotonic_ns()
    if args.pipeline:
        replies = pipeline(proc, sequence, args.pipeline, None if args.offline else args.fps, origin)
    while len(inputs) < (args.frames or 64):
        if sequence:
            line = adapters.canonical(dict(input=sequence[len(inputs)]))
        else:
            line = sys.stdin.buffer.readline(65537)
        if not line:
            break
        if len(line) > 65536:
            raise ValueError("request exceeds 64 KiB")
        request = json.loads(line)
        confirmation = []
        if request == {"op": "finish"}:
            break
        if type(request) is dict and "op" in request:
            queries += 1
            if queries > 256:
                raise ValueError("session command limit exceeded")
            if request["op"] == "object" and set(request) == {"op", "name", "tick"}:
                if not trace:
                    raise ValueError("no recorded tick")
                view = public_objects.snapshot(trace, request["name"], request["tick"])
                send(event="object", **view, frame_sha256=frames[folder / f"{request['tick']:04d}.png"])
                continue
            if request["op"] == "diff":
                if (not trace or not {"name", "before", "after"} <= request.keys()
                        or request.keys() - {"op", "name", "before", "after", "component", "properties", "generation"}):
                    raise ValueError("expected a bounded recorded object diff")
                request.pop("op")
                send(event="diff", **public_objects.compare_frames(trace, folder, **request))
                continue
            if request["op"] == "tune":
                if (not args.allow_tuning or set(request) - {"generation"} != {"op", "preset", "after"}
                        or type(request["after"]) is not int or not inputs or request["after"] != len(inputs)-1
                        or request["preset"] not in presets):
                    raise ValueError("expected enabled registered preset after the latest tick")
                preset = presets[request["preset"]]
                if "object" in preset:
                    target = preset["object"]
                    current = public_objects.history(trace, target)["rows"][-1]["generation"]
                    if type(request.get("generation")) is not int or not current or current != request["generation"]:
                        raise ValueError("stale or absent tuning target")
                    confirmation.append(dict(stream=schema["identities"][target], values=[current]))
                elif "generation" in request:
                    raise ValueError("preset does not register a generation")
                confirmation.append(dict(stream=preset["stream"], values=[preset["value"]]))
                request = dict(input=request["preset"], expect=confirmation)
        elif type(request) is dict and request.get("input") in presets:
            raise ValueError("use an explicit tune operation for presets")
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
        if args.pipeline:
            response, times = next(replies)
            requests.append(times)
        else:
            if sequence and not args.offline:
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
            if objects:
                trace["object_schema_sha256"] = public_objects.digest(schema)
        else:
            step = json.loads(response)
            if "provenance" in step:
                raise ValueError("expected build metadata on first response only")
            previous = trace["ticks"][-1]["snapshot"]["schema"]
            trace["ticks"].append(adapters.read_step(step, i, previous, schema))
        sample = trace["ticks"][-1]
        image = folder / f"{i:04d}.png"
        frames[image] = frame_hash(image)
        if objects:
            sample["frame_sha256"] = frames[image]
        checks = scenarios.evaluate(dict(inputs=inputs, expect=expected[-len(rules):]), schema, trace)
        last = dict(tick=i, action=action, observations=sample["streams"], checks=checks,
                    state_hash=sample["state_hash"], frame=image.name,
                    frame_sha256=frames[image])
        if condition is not None:
            last["breakpoint"] = recordings.matches(trace, i, condition)
        send(event="sample", sample=last)
        if confirmation and not all(row["pass"] for row in checks[-len(confirmation):]):
            break  # Preserve failure evidence without dispatching further actions.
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
    public_objects.registration(schema, actions)
    rule = recordings.condition(args.breakpoint, schema)
    sequence = None
    if args.offline and args.require_cadence:
        raise ValueError("offline capture has no live deadlines")
    if args.pipeline and rule is not None:
        raise ValueError("breakpoints need single input delivery")
    if args.inputs:
        if args.frames is not None or not args.inputs.is_file() or args.inputs.stat().st_size > 65536:
            raise ValueError("use a bounded input array without --frames")
        sequence = json.loads(args.inputs.read_bytes())
        if (not isinstance(sequence, list) or not 1 <= len(sequence) <= 64
                or any(type(action) is not str or action not in actions for action in sequence)):
            raise ValueError("expected 1..64 registered action names")
        args.frames = len(sequence)
    if args.frames is not None or args.fps or args.require_cadence or args.pipeline or args.offline:
        if not args.frames or not 1 <= args.frames <= 64 or not args.fps:
            raise ValueError("use --fps with --frames 1..64 or --inputs")
        if sequence is None:
            pair = config.get("record_sequence", {}).get(str(args.fps))
            if (type(pair) is not list or len(pair) != 2
                    or any(type(action) is not str or action not in actions for action in pair)):
                raise ValueError("no registered sequence for this rate")
            sequence = [pair[0]] + [pair[1]] * (args.frames - 1)
    if sequence and set(sequence).intersection(schema.get("presets", {})):
        raise ValueError("tuning requires explicit interactive commands")
    binary = args.adapter.resolve(strict=True)
    if args.pipeline and binary.name not in config.get("record_pipeline", []):
        raise ValueError("player does not register pipelined delivery")
    identity = hashlib.sha256(binary.read_bytes()).hexdigest()
    args.output.mkdir(parents=True)
    env = dict(os.environ, BLOODSPORT_PLAY_FRAMES=str(args.output.resolve()))
    flags = ["--pipeline", str(args.pipeline)] if args.pipeline else ["--interactive"]
    with subprocess.Popen([binary, *flags], env=env,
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
    for label in schema.get("identities", {}):
        public_objects.history(trace, label)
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
        summary["sequence"] = film.write(args.output, requests, trace, args.fps, args.frames,
                                         args.pipeline or 1, args.offline)
    send(event="finished", **summary)
    if args.require_cadence and not summary["sequence"]["all_slots_met"]:
        return 1
    return int(bool(failed))
