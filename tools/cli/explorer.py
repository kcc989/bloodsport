"""Runs of a controlled page for `rewind` and `reproduce`. app/explorer.blood has `explore`."""
import asyncio
import math
from time import perf_counter_ns

import adapters

FORMAT = "bloodsport.browser.1"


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


async def trial(browser, url, commands, contract, capture=None, profile=None, restore_at=None, save_pointer=False, saved=None, save_at=None):
    from playwright.async_api import Error, TimeoutError as BrowserTimeout
    page = await browser.new_page(viewport={"width": 640, "height": 400})
    rows, errors = [], []
    def log(message):
        if not errors:
            errors.append(str(message)[:4096])
    page.on("pageerror", log)
    page.on("console", lambda m: log(m.text) if m.type == "error" else None)
    result = dict(rows=rows, failure=None)
    async def execute():
        await page.goto(url + "?controlled=1")
        await page.wait_for_function("() => !!window.bloodsport", timeout=8000)
        result["renderer"] = await page.evaluate("String(window.bloodsport.renderer).slice(0,256)")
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
            else:
                row = await page.evaluate("cmd => window.bloodsport.step(cmd)", cmd)
            stepped = perf_counter_ns()
            if not isinstance(row, dict):
                raise ValueError("expected an observation map")
            if save_at is not None or saved and "data" in saved:
                from native_host import CHANNELS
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
            if result["failure"]:
                break
        if errors:
            result["failure"] = dict(kind="browser", message=errors[0])

    try:
        await asyncio.wait_for(execute(), 20)
    except (asyncio.TimeoutError, BrowserTimeout):
        result["failure"] = dict(kind="timeout")
    except (Error, ValueError, TypeError) as error:
        result["failure"] = dict(kind="host", message=(errors or [str(error)])[0])
    finally:
        await asyncio.wait_for(page.close(), 5)
    return result
