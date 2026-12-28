"""Bounded browser exploration for application-authored WebGPU hosts."""
import asyncio
import hashlib
import json
import math
import os
from threading import Thread
from time import perf_counter_ns

import adapters
import lifecycle
import portable
import sessions

FORMAT = "bloodsport.browser.1"


def validate(config, args):
    contract = config["explorer"]
    if (contract["protocol"] != FORMAT or not contract["ranges"]
            or not all(isinstance(contract[k], str) and contract[k] for k in ("frame", "tick"))):
        raise ValueError("expected a registered browser contract")
    for name, bounds in contract["ranges"].items():
        if (not name or not isinstance(bounds, list) or len(bounds) != 2
                or not all(type(v) in (int, float) and math.isfinite(v) for v in bounds)
                or bounds[0] > bounds[1]):
            raise ValueError("invalid inclusive observation range")
    if (not 1 <= args.cases <= 16 or not 1 <= args.steps <= 128
            or not 0 <= args.shrink <= 12 or args.seed is not None and not 0 <= args.seed < 2**64):
        raise ValueError("expected 1..16 cases, 1..128 steps, u64 seed, 0..12 shrink attempts")
    if not 0 <= args.profile_frames <= 128:
        raise ValueError("expected 0..128 profiled frames")
    if args.capture_failure and not args.on_failure:
        raise ValueError("capture requires --on-failure")
    if args.on_failure and args.on_failure.exists():
        raise ValueError("failure output already exists")
    corpus = json.loads(args.inputs.read_text()) if args.inputs else contract["corpus"]
    validate_commands(corpus)
    return [corpus] if args.inputs else [
        list(sessions.generate(args.seed, i, args.steps, corpus)) for i in range(args.cases)]


def validate_commands(corpus):
    if (not isinstance(corpus, list) or not 1 <= len(corpus) <= 128
            or len(adapters.canonical(corpus)) > 65536):
        raise ValueError("expected 1..128 commands up to 64 KiB")
    for cmd in corpus:
        if (not isinstance(cmd, dict) or type(cmd.get("steps")) is not int
                or not 1 <= cmd["steps"] <= 8 or cmd.get("key") not in (None, "Space")
                or type(cmd.get("click", False)) is not bool
                or cmd.keys() - {"key", "steps", "move", "click", "content", "input"}):
            raise ValueError("invalid browser command")
        if "move" in cmd:
            x, y = cmd["move"]
            if type(x) is not int or type(y) is not int or not 0 <= x < 640 or not 0 <= y < 400:
                raise ValueError("pointer outside 640x400 viewport")


def check(contract, row, frame, tick):
    for name, expected in ((contract["frame"], frame), (contract["tick"], tick)):
        if type(row.get(name)) is not int or row[name] != expected:
            return dict(kind="progress", stream=name, expected=expected, actual=row.get(name))
    for name, (lo, hi) in contract["ranges"].items():
        v = row.get(name)
        if type(v) not in (int, float) or not lo <= v <= hi:
            return dict(kind="range", stream=name, expected=[lo, hi], actual=v)


async def trial(browser, url, commands, contract, capture=None, profile=None, restore_at=None, save_pointer=False, saved=None, save_at=None, monitor=None):
    from playwright.async_api import Error, TimeoutError as BrowserTimeout
    page = await browser.new_page(viewport={"width": 640, "height": 400})
    rows, errors = [], []
    def log(message):
        if not errors:
            errors.append("browser error" if monitor else str(message)[:4096])
    page.on("pageerror", log)
    page.on("console", lambda m: log(m.text) if m.type == "error" else None)
    crashed = asyncio.Event()
    page.on("crash", lambda _: crashed.set())
    result = dict(rows=rows, failure=None)
    async def execute():
        await page.goto(url + "?controlled=1")
        await page.wait_for_function("() => !!window.bloodsport", timeout=8000)
        result["renderer"] = await page.evaluate("String(window.bloodsport.renderer).slice(0,256)")
        if monitor:
            monitor.application.info.update(browser=browser.version, renderer=result["renderer"])
            measuring = perf_counter_ns()
        tick = 0
        for i, cmd in enumerate(commands):
            if saved and i < restore_at:
                tick += cmd["steps"]
                continue
            start = perf_counter_ns()
            result["index"] = i
            if i == save_at:
                result["checkpoint"] = await page.evaluate("window.bloodsport.saveSolver()")
            if i == restore_at:
                result["restored"] = await page.evaluate("v => window.bloodsport.checkpoint(v)", saved)
            if "move" in cmd:
                await page.mouse.move(*cmd["move"])
            if cmd.get("click"):
                await page.locator("canvas").click()
            if cmd.get("key"):
                await page.keyboard.press(cmd["key"])
            dispatched = perf_counter_ns()
            if capture is not None and i == (restore_at if restore_at is not None else len(commands)-1):
                frame = await page.evaluate("""cmd => {
                    const start = performance.now();
                    const row = window.bloodsport.step(cmd);
                    const rendered = performance.now();
                    const canvas = document.querySelector("canvas");
                    if (canvas.width > 2048 || canvas.height > 2048) throw Error("surface too large");
                    const image = canvas.toDataURL("image/png").split(",")[1];
                    return {row, image, record:window.bloodsport.record?.(), phases_ms:{step:rendered-start, readback_png:performance.now()-rendered}};
                }""", cmd)
                row = frame.pop("row")
                capture.update(frame, index=i, tick=row[contract["tick"]])
            elif monitor:
                # Transfer only the registered numeric observations and progress counters.
                row, marks = await page.evaluate("""([cmd, names, count]) => {
                    const stamps = [];
                    let bad = false;
                    if (count) window.bloodsportMark = slot => {
                        if (bad || slot !== stamps.length || slot >= count) {
                            bad = true;
                            return 0;
                        }
                        stamps.push(performance.now());
                        return 1;
                    };
                    let step;
                    try { step = window.bloodsport.step(cmd); }
                    finally { if (count) delete window.bloodsportMark; }
                    if (!step || !names.every(k => Number.isFinite(step[k]))) return [null, []];
                    const marks = bad ? [] : stamps.map(t => Math.round((t - stamps[0]) * 1e6));
                    return [Object.fromEntries(names.map(k => [k, step[k]])), marks];
                }""", [cmd, list(monitor.fields), profile["markers"] if profile else 0])
                if errors:
                    monitor.fail("browser_error")
                monitor.confirm(i, row)
            else:
                row = await page.evaluate("cmd => window.bloodsport.step(cmd)", cmd)
            stepped = perf_counter_ns()
            if not isinstance(row, dict):
                raise ValueError("expected an observation map")
            if save_at is not None or saved and "data" in saved:
                from replay_host import CHANNELS
                values = await page.evaluate("window.bloodsport.motion()")
                for name, value in zip(CHANNELS, values, strict=True):
                    if type(value) not in (float, int) or not math.isfinite(value):
                        raise ValueError("invalid solver observation")
                    row["body." + name] = value
            adapters.canonical(row)
            rows.append(row)
            if save_pointer:
                result.setdefault("checkpoints", []).append(await page.evaluate("window.bloodsport.savePointer()"))
            tick += cmd["steps"]
            result["failure"] = check(contract, row, i+1, tick)
            if profile is not None and len(profile["samples"]) < profile["limit"]:
                profile["samples"].append(dict(index=i, case=profile["case"],
                    input_ns=dispatched-start, step_roundtrip_ns=stepped-dispatched,
                    validate_ns=perf_counter_ns()-stepped))
                if monitor:
                    profile["samples"][-1]["marks"] = marks
            if result["failure"]:
                break
        if monitor:
            monitor.application.actions_ns = perf_counter_ns() - measuring
        if errors:
            result["failure"] = dict(kind="browser", message=errors[0])

    try:
        await asyncio.wait_for(execute(), monitor.timeout_ms / 1000 if monitor else 20)
        if monitor and result["failure"]:
            monitor.fail("browser_error")
    except lifecycle.Failure:
        raise
    except (asyncio.TimeoutError, BrowserTimeout):
        if monitor:
            monitor.fail("application_timeout")
        result["failure"] = dict(kind="timeout")
    except (Error, ValueError, TypeError) as error:
        if monitor:
            monitor.fail("application_crash" if crashed.is_set() else "browser_error")
        result["failure"] = dict(kind="host", message=(errors or [str(error)])[0])
    finally:
        if not monitor:
            await asyncio.wait_for(page.close(), 5)
        # A monitored trial owns its browser. The caller closes it even for stuck JS.
    return result


async def verify(browser, url, commands, contract, profile=None):
    first = await trial(browser, url, commands, contract, profile=profile)
    if first["failure"]:
        return first
    second = await trial(browser, url, commands, contract)
    if not second["failure"]:
        for i, (left, right) in enumerate(zip(first["rows"], second["rows"], strict=True)):
            if adapters.canonical(left) != adapters.canonical(right):
                second.update(index=i, failure=dict(kind="divergence", expected=left, actual=right))
                break
    return second


async def shrink(commands, result, budget, run):
    # Keep only reductions that reproduce the same failing assertion.
    failure = result["failure"]
    if failure["kind"] not in ("progress", "range"):
        return commands, result, 0
    commands = commands[:result["index"]+1]
    attempts = 0
    size = len(commands) // 2
    while size and attempts < budget:
        for i in range(0, len(commands), size):
            shorter = commands[:i] + commands[i+size:]
            if not shorter or attempts == budget:
                break
            attempts += 1
            candidate = await run(shorter)
            other = candidate["failure"]
            if other and (other["kind"], other.get("stream")) == (failure["kind"], failure["stream"]):
                commands, result = shorter[:candidate["index"]+1], candidate
                break
        else:
            size //= 2
            continue
        size = min(size, len(commands)//2)
    return commands, result, attempts


async def explore(args, config, batches, site, url):
    from playwright.async_api import async_playwright
    contract = config["explorer"]
    report = dict(project=config["name"], seed=args.seed, contract=contract,
                  files={str(f.relative_to(site)): hashlib.sha256(f.read_bytes()).hexdigest()
                         for f in sorted(site.rglob("*")) if f.is_file()}, cases=[])
    profile = dict(limit=args.profile_frames, samples=[]) if args.profile_frames else None
    if profile:
        report["profile"] = profile
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        report.update(browser=browser.version, mode="SwiftShader requested")
        for case, commands in enumerate(batches):
            async def run(inputs):
                return await verify(browser, url, inputs, contract)
            if profile:
                profile["case"] = case
            result = await verify(browser, url, commands, contract, profile=profile)
            digest = lambda data: hashlib.sha256(adapters.canonical(data).encode()).hexdigest()
            report["cases"].append(dict(index=case, steps=len(commands), inputs=digest(commands),
                                        observations=digest(result["rows"]), renderer=result.get("renderer")))
            if result["failure"]:
                reduced, proof, attempts = await shrink(commands, result, args.shrink, run)
                report.update(failure=result["failure"], index=result.get("index"),
                              attempts=attempts, reduced_length=len(reduced),
                              reduced_sha256=digest(reduced), proof_sha256=digest(proof))
                if args.on_failure:
                    args.on_failure.mkdir(parents=True)
                    if args.capture_failure and proof["failure"]["kind"] in ("range", "progress"):
                        import failure_pixels
                        capture = dict(proof=report["proof_sha256"])
                        again = await trial(browser, url, reduced, contract, capture)
                        if digest(again) == digest(proof) and "image" in capture:
                            try:
                                report["capture"] = failure_pixels.save_browser(
                                    capture, proof["rows"][-1], args.on_failure)
                            except (ValueError, OSError, ImportError) as exc:
                                report["capture_error"] = str(exc)
                        else:
                            report["capture_error"] = "assertion changed during readback"
                    for key, value in (("report", report), ("inputs", commands), ("trace", result),
                                       ("reduced", reduced), ("reduced-trace", proof)):
                        (args.on_failure / (key + ".json")).write_text(adapters.canonical(value) + "\n")
                break
        await browser.close()
    print(adapters.canonical(report))
    return int("failure" in report)


def main(args, folder, config, tmp):
    batches = validate(config, args)
    site = tmp / "web"
    portable.build(folder, config, site)
    with portable.server(site, 0) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            return asyncio.run(explore(args, config, batches, site, f"http://127.0.0.1:{server.server_port}/"))
        finally:
            server.shutdown()
