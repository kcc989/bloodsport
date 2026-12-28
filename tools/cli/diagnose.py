"""Compare selected observations of a browser host and a native host."""
import hashlib
from html import escape
import json
from pathlib import Path
import shutil
import subprocess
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
    parts = [HEADER, "<h1>Selected observations</h1>",
             "<p>Each build replays its own state. Absolute tolerances (otherwise exact) · "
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
            if rule["type"] == "number" and type(value) in (int, float):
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


def run(args):
    """Compare a browser host with a native host. Other projects and records are in Blood."""
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new diagnosis directory")
    inputs = json.loads(args.inputs.read_bytes())
    if type(inputs) is not list or not 1 <= len(inputs) <= LIMIT:
        raise ValueError(f"expected 1..{LIMIT} inputs")
    adapters.request_bytes(inputs)
    with tempfile.TemporaryDirectory() as tmp:
        folders = []
        for label, path in zip(("baseline", "candidate"), (args.baseline, args.candidate)):
            stage = Path(tmp) / label
            stage.mkdir()
            folders.append(projects.isolate(path, stage))
        configs = [projects.registration(folder) for folder in folders]
        if args.recorded or not all("diagnosis" in config for config in configs):
            raise ValueError("start this command through tools/cli/bloodsport")
        import host_diagnosis
        return host_diagnosis.run(args, Path(tmp), folders, configs, inputs)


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
