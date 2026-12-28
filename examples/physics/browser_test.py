"""Run the built example in a fresh headless Chromium with Playwright."""
import functools
import http.server
import os
import pathlib
import threading

from playwright.sync_api import sync_playwright

web = pathlib.Path(__file__).resolve().parents[2] / "backends/physics-rapier/target/web"
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(web))
with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page()
            page.on("pageerror", lambda error: print(error))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.wait_for_function("!document.querySelector('output').textContent.startsWith('Loading')")
            result = page.inner_text("output")
            print(browser.version, result)
            scrub = page.get_by_role("slider")
            scrub.fill("44")
            assert float(page.inner_text("#angle").split()[0]) > 0.60
            assert float(page.inner_text("#travel").split()[0]) > 1.40
            scrub.fill("134")
            assert float(page.inner_text("#angle").split()[0]) < -0.60
            assert float(page.inner_text("#travel").split()[0]) < -1.40
            page.get_by_role("button", name="Play").click()
            page.wait_for_function("document.querySelector('input').value === '179'")
            assert page.inner_text("button") == "Play"
            browser.close()
            if not result.startswith("PASS") or "10000 paired replay steps" not in result:
                raise SystemExit(1)
    finally:
        server.shutdown()
