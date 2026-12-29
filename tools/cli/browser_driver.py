"""Control the pages of one site for app/controlled.blood, which has all rules and verdicts. Needs Playwright.

Usage: browser_driver.py SITE [--live | --live-edit]. Each line of the standard input is a JSON request for one run in a
new page. This program writes one line for each result, and stops when its standard input ends.
A request with `observe` gets only the named numbers of each step. Without it, this program writes
the full observations and the error texts of the page. With --live, one page stays open and each
request reads it or, with --live-edit, commits new content.
"""
import asyncio
import json
import os
import sys
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from time import perf_counter_ns
from urllib.parse import unquote, urlsplit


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

# A picture must come from the same task as its step, before the browser clears the canvas.
CAPTURE = """command => {
    const start = performance.now();
    const row = window.bloodsport.step(command);
    const rendered = performance.now();
    const canvas = document.querySelector("canvas");
    if (canvas.width > 2048 || canvas.height > 2048) throw Error("surface too large");
    const image = canvas.toDataURL("image/png").split(",")[1];
    return [row, {image, record: window.bloodsport.record?.(),
                  phases_ms: {step: rendered - start, readback_png: performance.now() - rendered}}];
}"""


def say(**row):
    print(json.dumps(row, allow_nan=False), flush=True)


async def step(page, request, index, command):
    if "observe" in request:
        row, marks = await page.evaluate(STEP, [command, request["observe"], request["markers"]])
        return dict(row=row, marks=marks)
    picture = None
    if index == request.get("capture_at"):
        row, picture = await page.evaluate(CAPTURE, command)
    else:
        row = await page.evaluate("command => window.bloodsport.step(command)", command)
    if not isinstance(row, dict):
        raise ValueError("expected an observation map")
    if request.get("motion"):
        row.update(zip(request["motion"], await page.evaluate("window.bloodsport.motion()"), strict=True))
    result = dict(row=row)
    if picture:
        result["capture"] = picture
    if request.get("save_pointer"):
        result["saved"] = await page.evaluate("window.bloodsport.savePointer()")
    return result


async def play(page, url, request, errors):
    hidden = "observe" in request
    start_at, saved = request.get("restore_at"), request.get("saved")
    await page.goto(url + "?controlled=1")
    await page.wait_for_function("() => !!window.bloodsport", timeout=8000)
    say(renderer=await page.evaluate("String(window.bloodsport.renderer).slice(0,256)"))
    began = perf_counter_ns()
    for index, command in enumerate(request["commands"]):
        if saved and index < start_at:
            continue
        start = perf_counter_ns()
        if index == request.get("save_at"):
            say(save=await page.evaluate("window.bloodsport.saveSolver()"))
        if index == start_at:
            say(restored=await page.evaluate("saved => window.bloodsport.checkpoint(saved)", saved))
        if "move" in command:
            await page.mouse.move(*command["move"])
        if command.get("click"):
            await page.locator("canvas").click()
        if command.get("key"):
            await page.keyboard.press(command["key"])
        sent = perf_counter_ns()
        result = await step(page, request, index, command)
        if errors:
            if hidden:
                return dict(failure="browser_error")
            result["message"] = errors[0]
        say(input_ns=sent - start, step_ns=perf_counter_ns() - sent, **result)
    if errors:
        return dict(failure="browser_error", **({} if hidden else dict(kind="browser", message=errors[0])))
    return dict(actions_ns=perf_counter_ns() - began)


async def launch(engine):
    return await engine.chromium.launch(
        executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
        args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
              "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])


class Pages:
    """One browser for all runs. A run that must be stopped gets a new browser after it."""

    def __init__(self, engine, url, stopped):
        self.engine, self.url, self.stopped = engine, url, stopped
        self.browser = None

    async def open(self):
        self.browser = await launch(self.engine)

    async def close(self):
        if self.browser:
            await self.browser.close()
        self.browser = None

    async def run(self, request):
        from playwright.async_api import Error, TimeoutError as BrowserTimeout
        if not self.browser:
            await self.open()
        errors, crashes = [], []
        text = "observe" not in request

        def log(message):
            if not errors:
                errors.append(str(message)[:4096])

        try:
            page = await self.browser.new_page(viewport={"width": 640, "height": 400})
            page.on("pageerror", log)
            page.on("console", lambda m: log(m.text) if m.type == "error" else None)
            page.on("crash", lambda _: crashes.append(1))
            run = asyncio.create_task(play(page, self.url, request, errors))
            await asyncio.wait([run, self.stopped], timeout=request["timeout_ms"] / 1000,
                               return_when=asyncio.FIRST_COMPLETED)
            if not run.done():
                run.cancel()
            result = await run
            await page.close()
        except (asyncio.CancelledError, BrowserTimeout):
            result = dict(failure="application_timeout", **(dict(kind="timeout") if text else {}))
        except (Error, ValueError, TypeError) as error:
            result = dict(failure="application_crash" if crashes else "browser_error")
            if text:
                result.update(kind="host", message=(errors or [str(error)[:4096]])[0])
        if "failure" in result:
            # This also ends a page whose script never returns.
            await self.close()
        return result


class LivePage:
    """One page for all requests. It gets the site without an HTTP server."""

    def __init__(self, engine, site, writes):
        self.engine, self.site, self.writes = engine, Path(site).resolve(), writes
        self.browser = None

    async def answer(self, route):
        url = urlsplit(route.request.url)
        path = (self.site / (unquote(url.path).lstrip("/") or "index.html")).resolve()
        local = (url.scheme, url.netloc, route.request.method) == ("http", "127.0.0.1", "GET")
        if local and path.is_relative_to(self.site) and path.is_file():
            await route.fulfill(path=path)
        else:
            await route.abort()

    async def open(self):
        self.browser = await launch(self.engine)
        context = await self.browser.new_context(viewport={"width": 640, "height": 400}, service_workers="block",
                                                 accept_downloads=False)
        await context.route("**/*", self.answer)
        self.page = await context.new_page()
        await self.page.add_init_script("window.__bloodsportLocalInspector = " + json.dumps(dict(write=self.writes)))
        await self.page.goto("http://127.0.0.1/")

    async def close(self):
        if self.browser:
            await self.browser.close()

    async def run(self, request):
        from playwright.async_api import Error
        try:
            if request["op"] == "commit":
                return dict(committed=await self.page.evaluate(
                    "([revision, data]) => window.bloodsportInspector.commit(revision, data) === true",
                    [request["revision"], request["data"]]))
            shown = await self.page.wait_for_function("() => window.bloodsportInspector?.read()", timeout=5000)
            return dict(state=await shown.json_value())
        except Error:
            return dict(failure="browser_error")


async def control(connect):
    from playwright.async_api import async_playwright
    loop = asyncio.get_running_loop()
    stopped, requests = loop.create_future(), asyncio.Queue()

    def watch():
        # A blocked read of `sys.stdin` can abort Python at its end. This one cannot.
        pending = b""
        while data := os.read(0, 65536):
            *lines, pending = (pending + data).split(b"\n")
            for line in lines:
                loop.call_soon_threadsafe(requests.put_nowait, line)
        loop.call_soon_threadsafe(stopped.set_result, None)

    async with async_playwright() as engine:
        pages = connect(engine, stopped)
        try:
            await pages.open()
            say(browser=pages.browser.version)
            Thread(target=watch, daemon=True).start()
            while True:
                line = asyncio.create_task(requests.get())
                await asyncio.wait([line, stopped], return_when=asyncio.FIRST_COMPLETED)
                if not line.done():
                    line.cancel()
                    return
                say(**await pages.run(json.loads(line.result())))
        finally:
            await pages.close()


def main():
    site, *mode = sys.argv[1:]
    try:
        if mode:
            asyncio.run(control(lambda engine, _: LivePage(engine, site, mode == ["--live-edit"])))
            return
        with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=site)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}/"
            try:
                asyncio.run(control(lambda engine, stopped: Pages(engine, url, stopped)))
            finally:
                server.shutdown()
    except Exception:  # The caller only needs to know that there is no browser.
        say(failure="unavailable")


if __name__ == "__main__":
    main()
