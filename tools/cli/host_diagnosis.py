"""WebGPU versus Linux host diagnosis for registered controlled triangle scenes."""
import asyncio
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
from threading import Thread

import adapters
from adapters import canonical
import diagnose
import diagnostics
import explorer
import failure_pixels
import parity
import portable
import projects
import scenarios
from players.transport import fingerprint

FORMAT = "bloodsport.host-diagnosis.1"
DRIVER = Path(__file__).with_name("replay_host.py")


def registration(config):
    spec = config.get("diagnosis")
    if (type(spec) is not dict or type(spec.get("streams")) is not dict
            or type(config.get("explorer")) is not dict or type(config.get("reload")) is not dict):
        raise diagnostics.failure("invalid_schema", "expected a controlled host stream map")
    abi = config["explorer"].get("native")
    if (config["protocol"] != portable.PROTOCOL or config["explorer"].get("protocol") != explorer.FORMAT
            or spec.get("protocol") != FORMAT or not isinstance(spec.get("snapshot"), str)
            or spec["snapshot"] != config["reload"].get("snapshot")
            or abi != ("launch.v1" if config["solver"] else "pointer.v1")):
        raise diagnostics.failure("stale_schema", "incompatible controlled host registration")
    schema = dict(id=FORMAT, streams={k: dict(kind="event", type=v, per_tick=True)
                                     for k, v in spec["streams"].items()})
    with diagnostics.schema_errors():
        scenarios.validate_schema(schema)
    return dict(trace_schema=schema)


def allowances(items, selected, configs):
    result = {}
    for item in items:
        name, sep, text = item.partition("=")
        if (not sep or name in result or name not in selected or selected[name]["type"] != "number"
                or any(name not in c["explorer"]["coordinates"]
                       or name in (c["explorer"]["frame"], c["explorer"]["tick"]) for c in configs)):
            raise ValueError("select each registered numeric coordinate once for tolerance")
        bound = float(text)
        if not math.isfinite(bound) or not 0 <= bound <= .01:
            raise ValueError("coordinate tolerance must be finite in 0..0.01")
        result[name] = bound
    return result


def trace(config, commands, values):
    # These are observations for inspect/MCP, never serialized solver worlds.
    schema = registration(config)["trace_schema"]
    initial = previous = fingerprint(FORMAT)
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
                    snapshot=dict(schema="host.observations.1", payload=payload))
        scenarios.validate_tick(schema, tick)
        ticks.append(tick)
    return dict(format=adapters.FORMAT, example=config["name"], inputs=commands, ticks=ticks,
                initial=initial, trace_schema=schema, replay="diagnose-prefix")


async def browser_pair(url, commands, configs, measure_native, selected, tolerances, pixels):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            contract = configs[0]["explorer"]
            pointer = not configs[0]["solver"]
            original = await explorer.trial(browser, url, commands, contract, save_pointer=pointer)
            if original["failure"]:
                raise ValueError(f"browser trial failed: {original['failure']}")
            baseline = trace(configs[0], commands, original["rows"])
            surfaces = [[row["width"], row["height"]] for row in original["rows"]]
            if any(type(n) is not int or not 1 <= n <= 2048 for pair in surfaces for n in pair):
                raise ValueError("invalid controlled drawing surface")
            native = measure_native(surfaces)
            first, rows = diagnose.compare([baseline, native], selected, tolerances)
            start = first["tick"] if first else len(commands)//2
            capture = {} if pixels else None
            saved = original["checkpoints"][start-1] if start and pointer else None
            second = await explorer.trial(browser, url, commands, contract, capture=capture,
                                          restore_at=start, saved=saved)
            expected = dict(frames=start, snapshot=configs[0]["diagnosis"]["snapshot"])
            if (second["failure"] or second.get("restored") != expected
                    or second["renderer"] != original["renderer"]
                    or canonical(second["rows"]) != canonical(original["rows"][start if saved else 0:])):
                raise ValueError(f"browser checkpoint replay failed at {start}: {second['failure']}")
            return (baseline, first, rows, start, saved, capture, original["rows"][start],
                    dict(version=browser.version, renderer=original["renderer"], driver_request="SwiftShader"))
        finally:
            await browser.close()


def render(out, tmp, folder, capture, row):
    from PIL import Image
    import visual
    web = failure_pixels.save_browser(capture, row, out)
    size = failure_pixels.extent(row)
    before = failure_pixels.decode((out / "browser.png").read_bytes(), size)
    after, native = failure_pixels.render(tmp, folder, (tmp / "triangle.bin").read_bytes(), size)
    Image.frombytes("RGBA", size, after).save(out / "native.png")
    metrics = visual.analyze(before, after, visual.coverage(None, size), 0, 0, out / "diff.png")
    return dict(browser=web, native=native, exact=before == after, metrics=metrics)


def run(args, tmp, folders, configs, commands):
    explorer.validate_commands(commands)
    if any("input" in c or not configs[0]["solver"] and (c["steps"] != 1 or "key" in c)
           for c in commands):
        raise ValueError("expected registered host commands, one step per pointer input")
    selected = diagnose.contracts([registration(c) for c in configs], args.select)
    if configs[0]["explorer"]["native"] != configs[1]["explorer"]["native"]:
        raise ValueError("expected matching registered host ABIs")
    tolerances = allowances(args.tolerance, selected, configs)
    tools = {k: diagnose.tool(v)[1] for k, v in
             [("blood", "blood"), ("cc", os.getenv("BLOOD_CC", "clang")), ("linker", "wasm-ld")]}
    if configs[0]["solver"]:
        tools.update({name: diagnose.tool(name)[1] for name in ("rustc", "cargo")})
    site, linux = tmp / "web", tmp / "linux"
    builds = {}
    for label, folder, config, target in zip(("baseline", "candidate"), folders, configs, (site, linux)):
        builds[label] = dict(sources_sha256={s: diagnose.digest(folder / s)
                              for s in [projects.CONFIG, *config["isolated_sources"]]})
        portable.build(folder, config, target, native=target == linux)
        builds[label]["files_sha256"] = {str(p.relative_to(target)): diagnose.digest(p)
                                         for p in target.rglob("*") if p.is_file()}
    request = dict(abi=configs[1]["explorer"]["native"], commands=commands,
                   library=str(linux / ("lib" + configs[1]["module"] + ".so")))

    def sample(**options):
        return json.loads(subprocess.check_output([sys.executable, "-I", DRIVER], cwd=folders[1],
                          input=canonical(dict(request, **options)).encode(), timeout=30))

    pointer = not configs[1]["solver"]
    original = raw = native = None

    def measure_native(surfaces):
        nonlocal original, raw, native
        request["surfaces"] = surfaces
        original = sample(save_pointer=pointer)
        raw = original["rows"] if pointer else original
        native = trace(configs[1], commands, raw)
        return native

    with portable.server(site, 0) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/"
            baseline, first, rows, start, saved, capture, row, web = asyncio.run(
                browser_pair(url, commands, configs, measure_native, selected, tolerances, args.pixels))
        finally:
            server.shutdown()
    options = dict(capture=str(tmp / "triangle.bin"), capture_at=start) if args.pixels else {}
    local = original["checkpoints"][start-1] if pointer and start else None
    if canonical(sample(restore_at=start, saved=local, **options)) != canonical(raw[start if local else 0:]):
        raise ValueError(f"native checkpoint replay failed at {start}")
    out = tmp / "result"
    out.mkdir()
    builds["baseline"].update(backend="browser-wasm", **web)
    builds["candidate"].update(backend="linux-cdylib", driver_sha256=diagnose.digest(DRIVER))
    for label, recorded in (("baseline", baseline), ("candidate", native)):
        diagnose.write(out / (label + ".json"), recorded)
    method = "rebuild prefix and restore in memory"
    if pointer and start:
        method = "restore saved pointer state in fresh hosts"
        diagnose.write(out / "checkpoint.json", dict(baseline=saved, candidate=local))
    if not start:
        method = "fresh run"
    report = dict(format=FORMAT, match=first is None, ticks=len(commands), first_divergence=first,
                  inputs_sha256=parity.sha(commands), streams=selected, tolerances=tolerances,
                  resume_from=start, checkpoint=dict(method=method,
                  snapshot=configs[0]["diagnosis"]["snapshot"], verified_suffix=len(commands)-start),
                  surfaces=request["surfaces"], tools=tools, builds=builds, arch=platform.machine(), os=platform.system())
    if args.pixels:
        report["pixels"] = render(out, tmp, folders[1], capture, row)
    (out / "inputs.json").write_text(canonical(commands))
    diagnose.write(out / "report.json", report)
    diagnose.write(out / "observations.json", rows)
    (out / "timeline.html").write_text(diagnose.timeline(report, commands, rows))
    return diagnose.publish(args.output, out, report, rows)
