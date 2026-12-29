"""Control one page for app/controlled.blood, which has all rules and verdicts. Needs Playwright.

Standard input has one JSON line. This program then writes one line for each result, and stops
when its standard input ends. It never writes error texts of the page.
"""
import asyncio
import json
import os
import sys
from threading import Thread
from time import perf_counter_ns

import portable

# Only the named numbers and the marks leave the page.
STEP = """([command, names, count]) => {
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
    try { step = window.bloodsport.step(command); }
    finally { if (count) delete window.bloodsportMark; }
    if (!step || !names.every(k => Number.isFinite(step[k]))) return [null, []];
    const marks = bad ? [] : stamps.map(t => Math.round((t - stamps[0]) * 1e6));
    return [Object.fromEntries(names.map(k => [k, step[k]])), marks];
}"""


def say(**row):
    print(json.dumps(row), flush=True)


async def play(page, url, request, errors):
    await page.goto(url + "?controlled=1")
    await page.wait_for_function("() => !!window.bloodsport", timeout=8000)
    say(renderer=await page.evaluate("String(window.bloodsport.renderer).slice(0,256)"))
    began = perf_counter_ns()
    for command in request["commands"]:
        start = perf_counter_ns()
        if "move" in command:
            await page.mouse.move(*command["move"])
        if command.get("click"):
            await page.locator("canvas").click()
        if command.get("key"):
            await page.keyboard.press(command["key"])
        sent = perf_counter_ns()
        row, marks = await page.evaluate(STEP, [command, request["observe"], request["markers"]])
        if errors:
            return dict(failure="browser_error")
        say(row=row, input_ns=sent - start, step_ns=perf_counter_ns() - sent, marks=marks)
    return dict(failure="browser_error") if errors else dict(actions_ns=perf_counter_ns() - began)


async def control(request, url):
    from playwright.async_api import Error, TimeoutError as BrowserTimeout, async_playwright
    loop = asyncio.get_running_loop()
    stopped = loop.create_future()

    def watch():
        while os.read(0, 1):
            pass
        loop.call_soon_threadsafe(stopped.set_result, None)

    Thread(target=watch, daemon=True).start()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        say(browser=browser.version)
        errors, crashes = [], []
        try:
            page = await browser.new_page(viewport={"width": 640, "height": 400})
            page.on("pageerror", lambda _: errors.append(1))
            page.on("console", lambda m: errors.append(1) if m.type == "error" else None)
            page.on("crash", lambda _: crashes.append(1))
            run = asyncio.create_task(play(page, url, request, errors))
            await asyncio.wait([run, stopped], timeout=request["timeout_ms"] / 1000, return_when=asyncio.FIRST_COMPLETED)
            if not run.done():
                run.cancel()
            result = await run
        except (asyncio.CancelledError, BrowserTimeout):
            result = dict(failure="application_timeout")
        except (Error, ValueError, TypeError):
            result = dict(failure="application_crash" if crashes else "browser_error")
        finally:
            # This also ends a page whose script never returns.
            await browser.close()
    # The caller ends the input after this line, so the browser must be closed before it.
    say(**result)


def main():
    request = json.loads(sys.stdin.buffer.readline())
    with portable.server(request["site"], 0) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            asyncio.run(control(request, f"http://127.0.0.1:{server.server_port}/"))
        except Exception:  # The caller only needs to know that there is no browser.
            say(failure="unavailable")
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
