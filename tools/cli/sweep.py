"""Bounded preset comparisons via the existing local record and replay contracts."""
from fractions import Fraction
from pathlib import Path
import re
import shutil
import tempfile

import adapters
import audit
from adapters import canonical
import film
import lifecycle
from parity import sha
import public_objects
import scenarios
from session_export import read, visible_pixels, sha as file_sha

FORMAT = "bloodsport.sweep.1"
CLI = Path(__file__).with_name("bloodsport")


def validate(plan, suite):
    schema, actions, spec = suite["trace_schema"], suite["record_actions"], suite["record_sweep"]
    scenarios.validate_schema(schema)
    objects, presets = public_objects.registration(schema, actions)
    if (type(plan) is not dict or set(plan) != {"format", "revision", "candidates", "seeds", "metric",
                                               "direction", "steps", "frames", "generation"}
            or plan["format"] != FORMAT or not public_objects.name_ok(plan["revision"])
            or plan["revision"] != spec["revision"]):
        raise ValueError("invalid sweep plan or stale registration revision")
    names, seeds, frames, steps = (plan[k] for k in ("candidates", "seeds", "frames", "steps"))
    if (type(names) is not list or not 2 <= len(names) <= 8 or len(set(names)) != len(names)
            or type(seeds) is not list or not 1 <= len(seeds) <= 4 or len(set(seeds)) != len(seeds)
            or len(seeds)*len(names) > 16 or type(steps) is not int or not 1 <= steps <= 6
            or type(frames) is not list or len(frames) > 3 or frames != sorted(set(frames))
            or any(type(i) is not int or not 0 <= i < steps+2 for i in frames)):
        raise ValueError("expected 2..8 distinct presets, 1..4 seeds, <=16 trials, 1..6 steps and <=3 ordered frames")
    for seed in seeds:
        audit.validate_seed(seed)
    label, field, metric = spec["object"], spec["field"], plan["metric"]
    if (type(spec["baseline"]) not in (int, float) or not abs(spec["baseline"]) <= 2**53-1
            or label not in schema.get("identities", {}) or type(plan["generation"]) is not int
            or not 1 <= plan["generation"] < 2**53 or metric not in objects[label]
            or type(spec["metrics"]) is not list or metric not in spec["metrics"]
            or schema["streams"][metric]["type"] not in ("integer", "number")
            or plan["direction"] not in ("min", "max")
            or any(name not in presets or presets[name].get("object") != label
                   or presets[name]["stream"] != field for name in names)):
        raise ValueError("expected registered metrics and presets for the same tracked object")
    inputs = spec["corpus"]
    if (type(inputs) is not list or not 1 <= len(inputs) <= 32 or len(set(inputs)) != len(inputs)
            or any(action not in actions or action in presets for action in [spec["setup"], *inputs])):
        raise ValueError("invalid registered sweep inputs")
    if "timeline" in spec:
        fields = spec["timeline"]
        if (type(fields) is not list or not 1 <= len(fields) <= 4 or len(set(fields)) != len(fields)
                or metric not in fields or any(not public_objects.name_ok(a) for a in [spec["setup"], *inputs])
                or any(key not in objects[label] or schema["streams"][key]["type"] not in ("integer", "number")
                       for key in fields)):
            raise ValueError("timeline requires named inputs and 1..4 public numeric fields including the metric")
    return spec


def check_timeline(samples, plan, suite, score):
    fields = suite["record_sweep"]["timeline"]
    streams = suite["trace_schema"]["streams"]
    if (type(samples) is not list or len(samples) != plan["steps"] + 2
            or any(type(row) is not dict or set(row) != set(fields)
                   or any(type(v) not in scenarios.TYPES[streams[k]["type"]] or not abs(v) < 2**53
                          for k, v in row.items()) for row in samples)
            or canonical(samples[-1][plan["metric"]]) != canonical(score)):
        raise ValueError("invalid public sweep timeline or final score")


def execute(argv, payload=b"", cwd=None, timeout=60000):
    with lifecycle.trial([CLI, *argv], payload, cwd, lifecycle.Progress(timeout), limit=4 << 20) as lines:
        for _ in lines:
            pass


def checkpoint(trace):
    return sha([trace["initial"], trace["ticks"][0]["state_hash"], trace["ticks"][0]["streams"]])


def probe(adapter, suite, spec, plan, cwd=None, timeout=30000):
    data = adapters.execute_adapter(adapter, suite["name"], [spec["setup"]], schema=suite["trace_schema"],
                                    cwd=cwd, timeout_ms=timeout)
    fields = {item["stream"]: item["value"] for item in data["ticks"][0]["streams"]}
    key = suite["trace_schema"]["identities"][spec["object"]]
    if fields[key] != plan["generation"] or fields[spec["field"]] != spec["baseline"]:
        raise ValueError("stale object generation or unexpected initial tunable")
    if not data.get("provenance"):
        raise ValueError("sweep requires registered player provenance")
    return checkpoint(data), sha(data["provenance"])


def rank(plan, rows):
    scores = []
    for name in plan["candidates"]:
        values = [Fraction(str(r["value"])) for r in rows if r["preset"] == name]
        scores.append((name, sum(values)/len(values)))
    scores.sort(key=lambda p: p[1], reverse=plan["direction"] == "max")
    return [dict(preset=k, mean=float(score)) for k, score in scores]


def observation_digest(views):
    return sha([[r["input_hash"], r["state_hash"], r["fields"]] for r in views])


def results_digest(rows):
    return sha([{k: v for k, v in row.items() if k != "frames"} for row in rows])


def receipt(plan):
    pin = plan["binding"]
    if (set(plan) not in ({"binding", "sha256"}, {"binding", "sha256", "evidence_sha256"}) or not isinstance(pin, dict)
            or ("evidence_sha256" in plan and not re.fullmatch("[0-9a-f]{64}", plan["evidence_sha256"]))
            or set(pin) != {"plan", "suite_sha256", "adapter_sha256", "baseline_sha256",
                            "provenance_sha256", "results_sha256"}
            or any(type(v) is not str or not re.fullmatch("[0-9a-f]{64}", v)
                   for k, v in pin.items() if k != "plan")
            or plan["sha256"] != sha(pin)):
        raise ValueError("invalid sweep receipt")
    return pin


def trial_run(adapter, registration, folder, spec, plan, name, actions, baseline, provenance, binding,
              index, cwd=None, timeout=60000):
    commands = [dict(input=spec["setup"]), dict(op="tune", preset=name, after=0,
                generation=plan["generation"]), *(dict(input=x) for x in actions)]
    payload = "".join(canonical(c)+"\n" for c in commands).encode()
    try:
        execute(["record", "--allow-tuning", "--adapter", adapter, "--suite", registration,
                 "--output", folder], payload, cwd, timeout)
        path = folder / "trace.json"
        trace = read(path, 16 << 20)
        execute(["replay", path, "--adapter", adapter, "--allow-tuning"], cwd=cwd, timeout=timeout)
    except lifecycle.Failure as err:
        raise ValueError(f"trial {index} failed recording or exact replay ({err.reason})") from err
    views = public_objects.history(trace, spec["object"])["rows"]
    if (len(views) != len(commands) or any(r["generation"] != plan["generation"] for r in views)
            or views[0]["fields"][spec["field"]] != spec["baseline"]):
        raise ValueError("sweep target changed or baseline was not restored")
    start, build = checkpoint(trace), sha(trace.get("provenance"))
    if (start != baseline or build != provenance or trace["adapter_sha256"] != binding["adapter_sha256"]):
        raise ValueError("sweep baseline or player provenance changed")
    score = views[-1]["fields"][plan["metric"]]
    if not abs(score) <= 2**53-1:
        raise ValueError("metric outside supported range")
    if trace["inputs"] != [spec["setup"], name, *actions]:
        raise ValueError("unexpected trial inputs")
    return trace, views, score


def run(args):
    if (not args.allow_tuning or args.name != "session" or args.frames is not None or args.fps
            or args.inputs or args.require_cadence or args.offline or args.pipeline or args.breakpoint is not None):
        raise ValueError("use --sweep with --allow-tuning and no other recording mode")
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new sweep output")
    suite = read(args.suite, 1 << 20)
    plan = read(args.sweep, 65536)
    pin = None
    if isinstance(plan, dict) and "binding" in plan:
        pin = receipt(plan)
        plan = pin["plan"]
    spec = validate(plan, suite)
    adapter = args.adapter.resolve(strict=True)
    binding = dict(plan=plan, suite_sha256=sha(suite), adapter_sha256=file_sha(adapter.read_bytes()))
    if pin is not None and any(pin.get(k) != v for k, v in binding.items()):
        raise ValueError("stale sweep receipt, suite or player changed")
    baseline, provenance = probe(adapter, suite, spec, plan)
    if pin is not None and (pin.get("baseline_sha256") != baseline or pin.get("provenance_sha256") != provenance):
        raise ValueError("sweep setup or provenance differs from receipt")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp)
        out = stage / "report"
        out.mkdir(mode=0o700)
        registration = stage / "suite.json"
        registration.write_text(canonical(suite))
        rows = []
        for seed in plan["seeds"]:
            actions = audit.generate({"inputs": spec["corpus"]}, seed, plan["steps"])
            for name in plan["candidates"]:
                index = len(rows)
                with tempfile.TemporaryDirectory(dir=stage) as trial:
                    folder = Path(trial) / "record"
                    trace, views, score = trial_run(adapter, registration, folder, spec, plan, name, actions,
                                                    baseline, provenance, binding, index)
                    path = folder / "trace.json"
                    frames = []
                    for tick in plan["frames"]:
                        image = visible_pixels(film.decode(folder / f"{tick:04d}.png", views[tick]["frame_sha256"]))
                        target = out / f"{index:02d}-{tick:02d}.png"
                        image.save(target)
                        frames.append(dict(tick=tick, file=target.name, rgba_sha256=file_sha(image.tobytes()), size=image.size))
                    if args.private_traces:
                        shutil.copyfile(path, out / f"{index:02d}.trace.json")
                    rows.append(dict(seed=seed, preset=name, value=score, frames=frames,
                                     inputs_sha256=sha(trace["inputs"]), result_sha256=observation_digest(views)))
                    if "timeline" in spec:
                        samples = [{k: view["fields"][k] for k in spec["timeline"]} for view in views]
                        check_timeline(samples, plan, suite, score)
                        rows[-1]["timeline"] = samples
        # A fresh final process must also return the exact initial observation.
        if (probe(adapter, suite, spec, plan) != (baseline, provenance)
                or file_sha(adapter.read_bytes()) != binding["adapter_sha256"]):
            raise ValueError("fresh baseline differs after sweep")
        binding.update(provenance_sha256=provenance, baseline_sha256=baseline,
                       results_sha256=results_digest(rows))
        if pin is not None and pin != binding:
            raise ValueError("sweep observations differ from pinned run")
        report = dict(format=FORMAT, plan=plan, ranking=rank(plan, rows), trials=rows, fresh_baseline=True)
        (out / "report.json").write_text(canonical(report)+"\n")
        (out / "receipt.json").write_text(canonical(dict(binding=binding, sha256=sha(binding),
            evidence_sha256=sha([binding, report])))+"\n")
        out.rename(args.output)
    print(canonical(report))
