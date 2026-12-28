"""Compare the optional consumer in native Blood and Chromium WASM."""
import ctypes
import functools
import http.server
import os
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright
from endurance import browser_replay
from handoff import run as verify_handoff

lib = ctypes.CDLL(str(Path("motion.so").resolve()))
lib.root_trace.restype = ctypes.c_float
native = lib.root_trace()
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory="web")
with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            web = page.evaluate("""async () => {
                async function load(path, env = {}) {
                    const bytes = await (await fetch(path)).arrayBuffer();
                    const {instance} = await WebAssembly.instantiate(bytes, {env});
                    instance.exports.__wasm_call_ctors?.();
                    return instance.exports;
                }
                const app = await load('motion.wasm', await load('solver.wasm'));
                return app.root_trace();
            }""")
            browser_replay(page, lib)
            if os.getenv("ROTATION_AUDIT") == "1":
                from rotation import audit
                audit(page, lib)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{server.server_port}/?test")
            page.wait_for_function("document.body.dataset.frames || false", timeout=10000)
            assert page.locator("body").get_attribute("data-frames")=="1437"
            print("128 motion controllers browser p50 / p95 ms",page.locator("body").get_attribute("data-ms"))
            page.locator("#cycle").click()
            assert "1.400 m achieved" in page.inner_text("#metrics")
            page.locator("#cycle").click()
            assert page.inner_text("#feedback")=="Wall contact"
            page.locator("#z").fill("2")
            page.locator("#cycle").click()
            assert not page.inner_text("#feedback")
            page.locator("#stop").click()
            assert page.locator("#gain").input_value()=="0"
            page.locator("#mode").select_option("1")
            page.locator("#play").click()
            page.wait_for_function("parseInt(document.querySelector('#metrics').textContent.split(' ')[1])>15")
            page.locator("#play").click()
            page.locator("#reset").click()
            page.locator("#one").click()
            assert "Frame 1 " in page.inner_text("#metrics")
            page.locator("#mode").select_option("5")
            page.locator("#cycle").click()
            assert "1.400 m achieved" in page.inner_text("#metrics")
            assert "Sole height" in page.inner_text("#feet")
            page.locator("#mode").select_option("6")
            page.locator("#cycle").click()
            page.locator("#cycle").click()
            assert page.inner_text("#feedback")=="Wall contact"
            page.locator("#mode").select_option("7")
            page.locator("#snap").fill("0.45")
            for _ in range(30):
                page.locator("#one").click()
            assert "Snap 0.397 m" in page.inner_text("#feedback")
            page.locator("#cycle").click()
            assert "Air ticks 1" in page.inner_text("#feedback")
            assert "Stop 0.483 m in 0.500 s · Turn 1.000 s" in page.inner_text("#braking")
            page.locator("#grade").select_option("1")
            assert "Stop 0.517 m" in page.inner_text("#braking")
            assert "3.27 mm" in page.inner_text("#braking")
            page.locator("#rest").select_option("1")
            assert "Stop 0.517 m" in page.inner_text("#braking") and "0.00 mm" in page.inner_text("#braking")
            assert "gravity 3.27 mm · With hold 0.00 mm" in page.inner_text("#drift")
            page.locator("#grade").select_option("0")
            page.locator("#drag").fill("2")
            page.locator("#rate").fill("180")
            assert "Stop 0.229 m" in page.inner_text("#braking") and "Turn 0.500 s" in page.inner_text("#braking")
            print("1440 drive frames, grades and moving support matched, braking and facing controls passed")
            assert not errors, errors
            print("60 sampled poses and 1437 browser motion frames matched, controls passed")
            page.get_by_role("link",name="Impulse study →").click()
            page.wait_for_function("document.querySelector('#events').textContent.includes('Wall')")
            assert "Stopped X at tick 149" in page.inner_text("#events")
            page.goto(f"http://127.0.0.1:{server.server_port}/impact.html?test")
            page.wait_for_function("document.body.dataset.frames || false",timeout=10000)
            assert page.locator("body").get_attribute("data-frames")=="1470"
            page.locator("#scenario").select_option("1")
            assert "240.20 m/s" in page.inner_text("#events") and "-4.0033 m" in page.inner_text("#delta")
            assert page.locator("#b").is_disabled()
            page.locator("#scenario").select_option("0")
            page.locator("#b").fill("0.5")
            assert "4.00 m/s → 2.00 m/s" in page.inner_text("#events")
            page.locator("#lift").click()
            assert "Tick 45 · Air" in page.inner_text("#state")
            page.locator("#land").click()
            assert "Tick 99 · Moving deck" in page.inner_text("#state")
            page.locator("#b").fill("0")
            page.locator("#y").fill("0")
            page.locator("#f").fill("12")
            page.locator("#land").click()
            assert "Tick 94 · Moving deck" in page.inner_text("#state")
            assert "Stopped X at tick 134" in page.inner_text("#events")
            page.locator("#wall").click()
            assert "Tick 27" in page.inner_text("#state")
            page.locator("#play").click()
            page.wait_for_function("parseInt(document.querySelector('#time').value)>30")
            page.locator("#play").click()
            assert not errors, errors
            print("1470 impact frames repeated and matched, barrier, impulse, ledge and landing controls passed")
            page.goto(f"http://127.0.0.1:{server.server_port}/corner.html?test")
            page.wait_for_function("window.cornerSample !== undefined")
            error = page.evaluate("""async () => {
                const cases = await (await fetch("corner.json")).json()
                let worst = 0
                for (const [s,k,ref] of cases) {
                    const a = cornerSample(s,k), b = cornerSample(s,k)
                    a.forEach((v,i) => {
                        if (!Number.isFinite(v) || v !== b[i]) throw Error("unstable contact")
                        worst = Math.max(worst,Math.abs(v-ref[i]))
                    })
                }
                return worst
            }""")
            assert error < .0001, error
            assert "-3.84" in page.inner_text("#result")
            page.locator("#order").select_option("CBA")
            assert "-4.80" in page.inner_text("#result")
            page.locator("#side").fill("2")
            page.locator("#gain").fill("0")
            assert "3.25" in page.inner_text("#result") and not errors, errors
            print("81 repeated corner cases, maximum native/browser error", error)
            page.goto(f"http://127.0.0.1:{server.server_port}/handoff.html?test")
            page.wait_for_function("window.poseTrace !== undefined")
            verify_handoff(lib, page)
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
print(f"3 m animation, collision-limited travel {native:.7f} native, {web:.7f} browser")
assert 1.62 < native < 1.66 and abs(native-web) < .0001
