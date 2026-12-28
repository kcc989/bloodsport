"""Application-registered content reloads and bounded native scenario exploration."""
import hashlib
import json
import subprocess
import sys
import tempfile

import adapters
import scenarios


def apply_content(path, rule, command):
    if path.stat().st_size > 65536:
        raise ValueError("content exceeds 64 KiB")
    data = json.loads(path.read_text())
    if (not rule["schema"] or data["schema"] != rule["schema"]
            or data["snapshot"] != rule["snapshot"]):
        raise ValueError("content or snapshot schema mismatch")
    fields = data["fields"]
    if (not isinstance(fields, dict) or not fields or fields.keys() != rule["fields"].keys()
            or any(type(fields[k]) not in scenarios.TYPES[t] for k, t in rule["fields"].items())):
        raise ValueError("content does not match registered fields")
    if type(command) is not dict or command.keys() & fields.keys():
        raise ValueError("command must be an object excluding registered content fields")
    return {**command, **fields}


def session(args, config, binary):
    rule = config["reload"]
    # Preserve room for the replay request envelope and separators.
    remaining = 16 * 1024 * 1024 - 128
    trace = None
    failed = False
    if args.record and args.record.exists():
        raise ValueError("record file already exists")
    for line in sys.stdin:
        try:
            cmd = apply_content(args.content, rule, json.loads(line))
            size = len(adapters.canonical(adapters.canonical(cmd))) + 1
            if size > remaining:
                raise ValueError("session would exceed the replay request limit")
            commands = trace["inputs"] + [cmd] if trace else [cmd]
            prior = trace["ticks"][-1] if trace else None
            step = adapters.execute_adapter(binary, config["name"], commands, len(commands) - 1,
                                            prior, cwd=args.project, schema=config["trace_schema"])
            tick = step["ticks"][0]
            if tick["snapshot"]["schema"] != rule["snapshot"]:
                raise ValueError("application snapshot is incompatible with content")
            remaining -= size
            if trace is None:
                trace = step
            else:
                trace["inputs"] = commands
                trace["ticks"].append(tick)
            print(adapters.canonical(dict(accepted=True, command=cmd, result=tick)), flush=True)
        except (ValueError, KeyError, OSError, TypeError, subprocess.CalledProcessError) as error:
            failed = True
            print(adapters.canonical(dict(accepted=False, error=str(error))), flush=True)
    if trace and args.record:
        with args.record.open("x") as file:
            json.dump(trace, file)
    if failed or not trace:
        raise SystemExit(1)


def generate(seed, case, count, corpus):
    for step in range(count):
        key = f"bloodsport.v1/{seed}/{case}/{step}".encode()
        index = int.from_bytes(hashlib.sha256(key).digest()[:8], "big") % len(corpus)
        yield corpus[index]


def stalled(trace, stream, window):
    last = None
    for tick in trace["ticks"]:
        current = adapters.canonical(next(row["value"] for row in tick["streams"]
                                          if row["stream"] == stream))
        if current != last:
            last, changed = current, tick["tick"]
        elif tick["tick"] - changed >= window:
            return tick["tick"]
    return None


def fuzz(args, config, binary):
    if (not 0 <= args.seed < 2**64 or not 1 <= args.cases <= 128
            or not 1 <= args.steps <= 512 or not 1 <= args.timeout_ms <= 10000):
        raise ValueError("expected u64 seed, 1..128 cases, 1..512 steps, 1..10000 ms")
    if args.on_failure and args.on_failure.exists():
        raise ValueError("failure directory already exists")
    rule = config["fuzz"]
    corpus = rule["corpus"]
    if not isinstance(corpus, list) or not 1 <= len(corpus) <= 4096:
        raise ValueError("expected a corpus of 1..4096 commands")
    if len(adapters.canonical(corpus)) > 1024 * 1024:
        raise ValueError("corpus exceeds 1 MiB")
    if any((len(adapters.canonical(adapters.canonical(c))) + 1) * args.steps
           > 16 * 1024 * 1024 - 128 for c in corpus):
        raise ValueError("reduce steps or command size to fit adapter requests")
    schema = config["trace_schema"]
    progress = rule.get("progress")
    if progress is not None:
        stream, window = progress["stream"], progress["window"]
        if (not schema["streams"][stream].get("per_tick") or type(window) is not int
                or not 1 <= window < args.steps):
            raise ValueError("progress needs a per-tick stream and window shorter than steps")
    report = dict(seed=args.seed, cases=args.cases, steps=args.steps, timeout_ms=args.timeout_ms,
                  project=config["name"], binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  generator="bloodsport.v1", progress=progress)
    digest = hashlib.sha256()
    for case in range(args.cases):
        commands = list(generate(args.seed, case, args.steps, corpus))
        payload = adapters.request_bytes(commands)
        digest.update(payload)
        trace = None
        try:
            with tempfile.TemporaryFile() as out:
                subprocess.run([binary], input=payload, cwd=args.project, check=True,
                               stdout=out, timeout=args.timeout_ms / 1000)
                if out.tell() > 64 * 1024 * 1024:
                    raise ValueError("trace exceeds 64 MiB")
                out.seek(0)
                trace = adapters.read_trace(out, config["name"], commands, 0, None,
                                            None, None, schema)
            tick = stalled(trace, stream, window) if progress is not None else None
            if tick is None:
                continue
            failure = dict(kind="stalled", tick=tick, stream=stream)
        except subprocess.TimeoutExpired:
            failure = dict(kind="timeout")
        except subprocess.CalledProcessError as error:
            failure = dict(kind="crash" if error.returncode < 0 else "exit", code=error.returncode)
        except (KeyError, TypeError, ValueError) as error:
            failure = dict(kind="protocol", error=str(error))
        report.update(case=case, failure=failure, inputs_sha256=digest.hexdigest())
        if args.on_failure:
            dest = args.on_failure
            dest.mkdir(parents=True)
            for name, obj in (("report", report), ("inputs", commands), ("trace", trace)):
                if obj is not None:
                    (dest / (name + ".json")).write_text(adapters.canonical(obj) + "\n")
        print(adapters.canonical(report))
        raise SystemExit(1)
    print(adapters.canonical(dict(report, inputs_sha256=digest.hexdigest())))
