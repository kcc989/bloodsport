"""Validate a standalone Pilot project against native and browser service bindings."""
import argparse
import ctypes as c
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import subprocess
from threading import Thread

from playwright.sync_api import sync_playwright


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def check(project):
    sdk = project / "sdk"
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=sdk, check=True)
    lock = json.loads((sdk / "sdk.lock.json").read_text())
    require(set(lock["packages"]) == set(lock["hosts"]) == {"bloodsport.nav", "physics"},
            "unexpected dependencies")
    lib = c.CDLL(str(project / "libtrace.so"))
    require(lib.pilot_abi() >> 16 == 1, "incompatible ABI")
    lib.pilot_run.argtypes = [c.POINTER(c.c_float), c.c_size_t, c.c_uint32]
    lib.pilot_run.restype = c.c_uint32

    def native(mode, capacity=540):
        data = (c.c_float * 544)()
        c.memset(data, 165, c.sizeof(data))
        n = lib.pilot_run(data, capacity, mode)
        require(n in (0, 180) and all(x == 165 for x in bytes(data)[n*12:]), "unexpected extent")
        return data[:3*n]

    require(not native(0, 539) and not native(2), "native accepted invalid request")
    report = dict(revision=lock["revision"], archive=lock["archive_sha256"], cases=[])
    files = ["libtrace.so", "trace.h", "web/app.wasm", "web/solver.wasm", "web/avoid.wasm",
             "web/index.html", "web/steering.mjs", "sdk/sdk.lock.json"]
    report["sha256"] = {p: hashlib.sha256((project / p).read_bytes()).hexdigest() for p in files}
    handler = partial(SimpleHTTPRequestHandler, directory=str(project / "web"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("() => !!window.pilot", timeout=15000)
        require(page.evaluate("[pilot.run(0,539),pilot.run(2)]") == [[], []], "WASM extent")
        report["browser"] = browser.version
        for mode in (0, 1):
            a = native(mode)
            b = page.evaluate("i => pilot.traces[i]", mode)
            require(len(a) == len(b) == 540, "incomplete trace")
            require(a == native(mode) and b == page.evaluate("i => pilot.run(i)", mode), "unstable replay")
            require(all(map(math.isfinite, a+b)), "nonfinite output")
            error = max(abs(x-y) for x, y in zip(a, b))
            contacts = sum(a[2::3])
            gap = min(math.hypot(x,z-0.15)-0.65 for x,z in zip(a[::3],a[1::3]))
            result = dict(steering=bool(mode), max_delta=error, contacts=contacts, clearance=gap,
                          end_x=a[-3], end_z=a[-2])
            print(result)
            require(error <= 0.001 and a[2::3] == b[2::3], "native/WASM divergence")
            require(contacts > 0 if mode == 0 else contacts == 0 and gap > 0 and a[-3] > 2,
                    "unexpected steering behavior")
            report["cases"].append(result)
        page.locator("canvas").screenshot(path=project / "traces.png")
        page.locator("input").press("Home")
        require(page.locator("output").inner_text() == "1 / 180", "scrubber did not rewind")
        require(not errors, errors)
        browser.close()
        server.shutdown()
    (project / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    check(parser.parse_args().project.resolve())
