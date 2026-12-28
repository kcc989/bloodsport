"""Compare selected observations from trusted projects or public JSON records."""
import hashlib
from html import escape
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

import adapters
import diagnostics
from adapters import canonical
import parity
import projects
import scenarios
from timeline import HEADER
from players.transport import fingerprint

FORMAT = "bloodsport.diagnosis.1"
RECORDED = "bloodsport.observations.1"
LIMIT = 4096


def digest(path):
    with path.open("rb") as data:
        sha = hashlib.sha256()
        for chunk in iter(lambda: data.read(1048576), b""):
            sha.update(chunk)
        return sha.hexdigest()


def tool(name):
    found = shutil.which(name)
    if not found:
        raise ValueError(f"missing compiler {name}")
    path = Path(found).absolute()
    version = subprocess.check_output([path, "--version"], text=True).splitlines()[0]
    return path, dict(name=path.name, version=version, sha256=digest(path))


def build(folder, config, blood, cc):
    files = {name: digest(folder / name) for name in [projects.CONFIG, *config["isolated_sources"]]}
    binary = folder.parent / "program"
    subprocess.run([blood, "build", config["entry"], "--dev", "-o", binary], cwd=folder,
                   env=dict(os.environ, BLOOD_CC=str(cc)), stdout=sys.stderr, check=True)
    return binary, dict(entry=config["entry"], sources_sha256=files, binary_sha256=digest(binary))


def execute(folder, binary, config, inputs, start=0, prior=None):
    result = adapters.execute_adapter(binary, config["name"], inputs, start, prior, cwd=folder,
                                      schema=config["trace_schema"])
    if "indexed_frame" in config:
        result["indexed_frame"] = config["indexed_frame"]
    return result


def contracts(configs, names):
    if len(set(names)) != len(names) or not 1 <= len(names) <= 32:
        raise ValueError("select 1..32 distinct registered streams")
    selected = {}
    for name in names:
        left, right = [c["trace_schema"]["streams"].get(name) for c in configs]
        if not left or not right:
            raise ValueError(f"missing registration for {name}")
        if canonical(left) != canonical(right):
            raise diagnostics.failure("stale_schema", f"incompatible stream contract for {name}")
        selected[name] = left
    return selected


def project(tick, selected):
    values = {name: [] for name in selected}
    for row in tick["streams"]:
        if row["stream"] in values:
            values[row["stream"]].append(row["value"])
    return values


def changed_fields(left, right, selected, tolerances=None):
    return {name: diff for name in selected
            if (diff := parity.difference(left[name], right[name], (tolerances or {}).get(name, 0)))}


def compare(traces, selected, tolerances=None):
    """Stream order is independent. Repeated observations within a stream stay ordered."""
    first = None
    rows = []
    seen = set()
    for i, pair in enumerate(zip(*(trace["ticks"] for trace in traces), strict=True)):
        if pair[0]["input_hash"] != pair[1]["input_hash"]:
            raise ValueError(f"input hash disagreement at tick {i}")
        values = [project(tick, selected) for tick in pair]
        for result in values:
            seen.update(name for name, observations in result.items() if observations)
        changes = changed_fields(*values, selected, tolerances)
        if changes and first is None:
            name = next(iter(changes))
            first = dict(tick=i, stream=name, difference=changes[name])
        rows.append(dict(tick=i, baseline=values[0], candidate=values[1], changes=changes))
    if seen != set(selected):
        raise ValueError("no observations on either side for " + ", ".join(sorted(set(selected)-seen)))
    return first, rows


def display(value):
    text = canonical(value)
    if len(text) > 256:
        text = text[:256] + "… (see JSON)"
    return escape(text)


def timeline(report, inputs, rows):
    first = report["first_divergence"]
    note = ("Recorded values only. No replay or restore performed." if report.get("backend") == "recorded"
            else "Each build replays its own state.")
    parts = [HEADER, "<h1>Selected observations</h1>",
             "<p>" + note + " Absolute tolerances (otherwise exact) · "
             + display(report.get("tolerances", {})) + "</p>"]
    if "pixels" in report:
        changed = report["pixels"]["metrics"]["exact_changes"]
        parts.append(f'<p>Input {report["resume_from"]} · {changed} changed pixels · browser, native and difference mask</p>')
        for image in ("browser", "native", "diff"):
            parts.append(f'<img style="float:none;width:31%;margin:0" src="{image}.png" alt="{image}">')
    if first:
        parts.append(f'<a class="fail" href="#t{first["tick"]}">First difference at input {first["tick"]}</a>')
    else:
        parts.append('<p class="pass">All selected observations matched</p>')
    for row, command in zip(rows, inputs):
        i = row["tick"]
        parts.append(f'<article id="t{i}"><h2>{i} · {display(command)}</h2>')
        for name, value in row["baseline"].items():
            parts.append(f"<p>{escape(name)} · <code>{display(value)}</code></p>")
            if name not in row["changes"] and canonical(value) != canonical(row["candidate"][name]):
                parts.append(f'<p>Within tolerance · {display(row["candidate"][name])}</p>')
            if name in row["changes"]:
                parts.append(f'<p class="fail">Candidate · <code>{display(row["candidate"][name])}</code></p>')
                parts.append(f'<p class="fail">Difference · {display(row["changes"][name])}</p>')
        parts.append("</article>")
    return "\n".join(parts)


def write(path, data):
    path.write_text(canonical(data) + "\n")


def observation_trace(name_of_app, schema, commands, values, protocol, snapshot, replay):
    initial = previous = fingerprint(protocol)
    ticks = []
    for i, (command, row) in enumerate(zip(commands, values, strict=True)):
        streams = []
        for name, rule in schema["streams"].items():
            value = row[name]
            if protocol != RECORDED and rule["type"] == "number" and type(value) in (int, float):
                value = float(value)
            streams.append(dict(tick=i, stream=name, kind="event", value=value))
        previous = fingerprint(canonical(previous) + canonical(command))
        payload = canonical(row)
        tick = dict(tick=i, streams=streams, input_hash=previous, state_hash=fingerprint(payload),
                    snapshot=dict(schema=snapshot, payload=payload))
        scenarios.validate_tick(schema, tick)
        ticks.append(tick)
    return dict(format=adapters.FORMAT, example=name_of_app, inputs=commands, ticks=ticks,
                initial=initial, trace_schema=schema, replay=replay)


def recorded(args, tmp, inputs):
    if args.pixels or args.tolerance:
        raise ValueError("recorded comparison uses exact public observations only")
    records = []
    receipts = {}
    for label, path in (("baseline", args.baseline), ("candidate", args.candidate)):
        with path.open("rb") as file:
            data = file.read(16 * 1024 * 1024 + 1)
        if len(data) > 16 * 1024 * 1024:
            raise ValueError("observation record exceeds 16 MiB")
        item = json.loads(data)
        canonical(item)  # Reject non-finite numbers, including unselected values.
        if (type(item) is not dict or item.get("format") != RECORDED
                or canonical(item.get("inputs")) != canonical(inputs)
                or type(item.get("rows")) is not list or len(item["rows"]) != len(inputs)):
            raise ValueError("expected a public record with the same inputs and one row per input")
        schema = item["trace_schema"]
        scenarios.validate_schema(schema)
        if any(rule["kind"] != "event" or not rule.get("per_tick") for rule in schema["streams"].values()):
            raise ValueError("records require one event per stream per input")
        for i, row in enumerate(item["rows"]):
            if type(row) is not dict or row.keys() != schema["streams"].keys():
                raise ValueError(f"incorrect observation keys at tick {i}")
            scenarios.validate_tick(schema, dict(tick=i, streams=[
                dict(stream=k, kind="event", value=v) for k, v in row.items()]))
        records.append(item)
        receipts[label] = dict(record_sha256=hashlib.sha256(data).hexdigest())
    if records[0]["trace_schema"]["id"] != records[1]["trace_schema"]["id"]:
        raise diagnostics.failure("stale_schema", "recorded schema IDs differ")
    selected = contracts(records, args.select)
    schema = dict(id=records[0]["trace_schema"]["id"], streams={
        name: dict(kind="event", type=rule["type"], per_tick=True) for name, rule in selected.items()})
    traces = [observation_trace("recorded", schema, inputs,
              [{name: row[name] for name in selected} for row in record["rows"]],
              RECORDED, RECORDED, "observations-only") for record in records]
    first, rows = compare(traces, selected)
    report = dict(format=FORMAT, backend="recorded", match=first is None, first_divergence=first,
                  ticks=len(inputs), inputs_sha256=parity.sha(inputs), streams=schema["streams"],
                  resume_from=None, builds=receipts)
    out = tmp / "result"
    out.mkdir()
    for name, value in zip(("baseline", "candidate", "observations", "inputs", "report"),
                           [*traces, rows, inputs, report]):
        write(out / (name + ".json"), value)
    (out / "timeline.html").write_text(timeline(report, inputs, rows))
    return publish(args.output, out, report, rows)


def run(args, reserved):
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new diagnosis directory")
    inputs = json.loads(args.inputs.read_bytes())
    if type(inputs) is not list or not 1 <= len(inputs) <= LIMIT:
        raise ValueError(f"expected 1..{LIMIT} inputs")
    adapters.request_bytes(inputs)
    with tempfile.TemporaryDirectory() as tmp:
        if args.recorded:
            return recorded(args, Path(tmp), inputs)
        folders = []
        for label, path in zip(("baseline", "candidate"), (args.baseline, args.candidate)):
            stage = Path(tmp) / label
            stage.mkdir()
            folders.append(projects.isolate(path, stage))
        configs = [projects.registration(folder) for folder in folders]
        if all("diagnosis" in config for config in configs):
            import host_diagnosis
            return host_diagnosis.run(args, Path(tmp), folders, configs, inputs)
        if args.tolerance or args.pixels:
            raise ValueError("tolerances and pixels require two registered browser/native projects")
        for config in configs:
            if (config["protocol"] != adapters.FORMAT or "trace_schema" not in config
                    or config["name"] in reserved):
                raise ValueError("use observable v2 projects with non-builtin application names")
            scenarios.validate_count(config, inputs)
        selected = contracts(configs, args.select)
        blood, compiler = tool("blood")
        cc, driver = tool(os.getenv("BLOOD_CC", "clang"))
        builds = [build(folder, config, blood, cc) for folder, config in zip(folders, configs)]
        traces = [execute(folder, binary, config, inputs)
                  for folder, (binary, _), config in zip(folders, builds, configs)]
        first, rows = compare(traces, selected)
        start = first["tick"] if first else len(inputs)//2
        report = dict(format=FORMAT, match=first is None, first_divergence=first, ticks=len(inputs),
                      streams=selected, inputs_sha256=parity.sha(inputs), resume_from=start,
                      backend="native-stdio", mode="--dev", os=platform.system(), arch=platform.machine(),
                      blood=compiler, cc=driver, builds={})
        out = Path(tmp) / "result"
        out.mkdir()
        for label, folder, (binary, info), config, trace in zip(
                ("baseline", "candidate"), folders, builds, configs, traces):
            prior = trace["ticks"][start-1] if start else None
            resumed = execute(folder, binary, config, inputs, start, prior)
            if (not start and resumed["initial"] != trace["initial"]
                    or canonical(resumed["ticks"]) != canonical(trace["ticks"][start:])):
                raise ValueError(f"{label} did not reproduce its own suffix from tick {start}")
            if digest(binary) != info["binary_sha256"]:
                raise ValueError(f"{label} binary changed during diagnosis")
            trace["adapter_sha256"] = info["binary_sha256"]
            path = out / (label + ".json")
            write(path, trace)
            report["builds"][label] = dict(info, trace_sha256=digest(path), example=config["name"],
                snapshot_schema=trace["ticks"][0]["snapshot"]["schema"], trace_schema=config["trace_schema"]["id"],
                verified_suffix=len(inputs)-start, checkpoint_tick=start-1 if start else None)
        (out / "inputs.json").write_text(canonical(inputs))
        write(out / "report.json", report)
        write(out / "observations.json", rows)
        (out / "timeline.html").write_text(timeline(report, inputs, rows))
        return publish(args.output, out, report, rows)


def publish(destination, out, report, rows):
    write(out / "manifest.json", dict(format="bloodsport.diagnosis-manifest.1",
          files_sha256={p.name: digest(p) for p in out.iterdir() if p.is_file()}))
    shutil.copytree(out, destination)
    summary = {key: report[key] for key in ("format", "match", "ticks", "first_divergence", "resume_from")}
    if "pixels" in report:
        summary.update(pixel_exact=report["pixels"]["exact"],
                       changed_pixels=report["pixels"]["metrics"]["exact_changes"])
    first = report["first_divergence"]
    if first:
        diagnostics.note("replay_diverged", "Selected observations differ between builds.",
                         tick=first["tick"], streams=list(rows[first["tick"]]["changes"]),
                         inputs_sha256=report["inputs_sha256"],
                         report=(destination / "report.json").absolute())
    print(canonical(summary))
    return int(not report["match"])
