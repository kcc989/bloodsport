"""Run the built example in a fresh headless Chromium with Playwright."""
import functools
import http.server
import os
import pathlib
import threading

from playwright.sync_api import sync_playwright
from articulated import browser as verify_articulated
from ballast import browser as verify_ballast
from clearance import browser as verify_clearance
from compound import browser as verify_compound
from inertia import browser as verify_inertia
from spring import browser as verify_spring
from rope import browser as verify_rope
from radial import browser as verify_radial
from recipe import browser as verify_recipe
from stream import browser as verify_stream
from network import browser as verify_network
from timeline import browser as verify_timeline

web = pathlib.Path(__file__).resolve().parents[2] / "backends/physics-rapier/target/web"
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(web))
with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(error))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.wait_for_function("!document.querySelector('output').textContent.startsWith('Loading')")
            result = page.inner_text("output")
            print(browser.version, result)
            verify_articulated(page, web / "articulated.bin")
            verify_ballast(page, web.parent / "sandbox" / "drop.so")
            verify_clearance(page)
            verify_compound(page, web.parent / "sandbox" / "drop.so")
            verify_inertia(page, web.parent / "sandbox" / "drop.so")
            verify_spring(page, web.parent / "sandbox" / "drop.so")
            verify_rope(page, web.parent / "sandbox" / "drop.so")
            verify_radial(page, web.parent / "sandbox" / "drop.so")
            verify_recipe(page, web.parent / "sandbox" / "drop.so")
            verify_stream(page, web.parent / "sandbox" / "drop.so")
            print(page.evaluate(pathlib.Path(__file__).with_name("gather.js").read_text()))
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
            limit = page.get_by_role("combobox", name="Hinge limit")
            limit.select_option("0.25")
            assert 0.21 < float(page.inner_text("#angle").split()[0]) < 0.29
            with page.expect_download() as pending:
                page.get_by_role("link", name="Save mechanism").click()
            preset = pending.value.path()
            assert preset.read_bytes() != (web/"mechanism.bpsc").read_bytes()
            limit.select_option("0.45")
            assert 0.41 < float(page.inner_text("#angle").split()[0]) < 0.49
            page.locator("#file").set_input_files(preset)
            page.wait_for_function("document.querySelector('#limit').value === '0.25'")
            page.locator("#file").set_input_files(web/"table.bpsc")
            page.wait_for_function("document.querySelector('#info').textContent.includes('Expected')")
            assert 0.21 < float(page.inner_text("#angle").split()[0]) < 0.29
            page.get_by_role("link", name="Open the tilt table").click()
            page.wait_for_function("document.querySelector('output').textContent.startsWith('2.00 s')")
            assert "x -" in page.inner_text("output")
            initial = page.locator("canvas").screenshot()
            page.get_by_role("checkbox").check()
            assert initial != page.locator("canvas").screenshot()
            page.get_by_role("slider").fill("-7")
            page.wait_for_function("document.querySelector('output').textContent.startsWith('2.00 s')")
            assert "x -" not in page.inner_text("output")
            page.get_by_role("button", name="Replay").click()
            assert "2.00 s" not in page.inner_text("output")
            script = pathlib.Path(__file__).with_name("scene_browser.js").read_text()
            assert page.evaluate(script) == 1408
            print("3696 seeded query verdicts, prepared handle limits and 64 removal cycles replayed twice")
            print("Tilt table, 32 rebuilds and 1408 native/browser mutation verdicts passed")
            page.goto(f"http://127.0.0.1:{server.server_port}/sandbox.html")
            page.wait_for_function("document.querySelector('#status').textContent.startsWith('Ready')")
            assert page.inner_text("#summary") == "3 bodies · 2 joints"
            canvas = page.locator("canvas")
            initial = canvas.screenshot()
            page.locator("#apply").click()
            assert "Applied" in page.inner_text("#status")
            page.locator("#step").click()
            assert "Frame 1 " in page.inner_text("#stats")
            assert canvas.screenshot() != initial
            page.locator("#reset").click()
            assert initial == canvas.screenshot()
            page.locator("#action").select_option("5")
            page.locator("#value").fill("4")
            page.locator("#apply").click()
            assert "Force X 4.000 N · Torque Z -1.000" in page.inner_text("#joint")
            page.locator("#action").select_option("6")
            page.locator("#value").fill("0.5")
            page.locator("#apply").click()
            page.locator("#step").click()
            assert "Torque Z -0.500" in page.inner_text("#joint")
            page.locator("#action").select_option("7")
            page.locator("#apply").click()
            assert "Force X 0.000 N · Torque Z 0.000" in page.inner_text("#joint")
            page.locator("#scene").select_option("terrain")
            page.wait_for_function("document.querySelector('#summary').textContent.startsWith('4 bodies')")
            page.locator("#open").set_input_files(web/"table.bpsc")
            page.wait_for_function("document.querySelector('#status').textContent.includes('Invalid graph')")
            page.locator("#step").click()
            assert "Frame 1 " in page.inner_text("#stats")
            page.locator("#action").select_option("3")
            page.locator("#index").fill("0")
            page.locator("#open").set_input_files(web/"radial.bpsc")
            page.wait_for_function("document.querySelector('#joint').textContent.includes('Rest 2.500 m')")
            page.locator("#index").fill("1")
            assert "Maximum 2.550 m" in page.inner_text("#joint")
            page.locator("#index").fill("0")
            page.locator("#open").set_input_files(web/"mechanism.bpsc")
            page.wait_for_function("document.querySelector('#joint').textContent.includes('Hinge')")
            page.wait_for_function("document.querySelector('#summary').textContent.startsWith('3 bodies')")
            page.locator("#action").select_option("3")
            assert "Hinge" in page.inner_text("#joint") and "Speed 1.25 rad/s" in page.inner_text("#joint")
            page.locator("#index").fill("1")
            assert "Slider" in page.inner_text("#joint") and "Position 1.50 m" in page.inner_text("#joint")
            page.locator("#index").fill("255")
            assert "No joint" in page.inner_text("#joint")
            page.locator("#index").fill("0")
            page.locator("#value").fill("-1.5")
            page.locator("#apply").click()
            assert "Applied" in page.inner_text("#status")
            assert "Speed -1.50 rad/s" in page.inner_text("#joint")
            page.locator("#play").click()
            page.wait_for_function("Number(document.querySelector('#stats').textContent.split(' ')[1]) > 20")
            page.locator("#play").click()
            page.locator("#action").select_option("4")
            page.locator("#apply").click()
            assert "Applied" in page.inner_text("#status")
            assert "Motor off" in page.inner_text("#joint")
            print("Live sandbox controls and load failure recovery passed")
            page.goto(f"http://127.0.0.1:{server.server_port}/lab.html?replay")
            page.wait_for_function("document.body.dataset.replayed === '271'")
            print("8960 browser positions, maximum coordinate error",page.locator("body").get_attribute("data-slide"),"m")
            page.locator("#mode").select_option("1")
            page.locator("#run").click()
            page.wait_for_function("Number(document.querySelector('#state').textContent.split(' ')[1]) >= 20")
            page.locator("#run").click()
            page.locator("#mode").select_option("0")
            page.locator("#low").check()
            page.locator("#one").click()
            assert "0.56" in page.inner_text("#state")
            page.locator("#reverse").click()
            page.locator("#one").click()
            assert "Frame 2" in page.inner_text("#state")
            page.locator("#reset").click()
            assert "Frame 0" in page.inner_text("#state")
            print("271 native/browser controller frames and interactive controls passed")
            page.goto(f"http://127.0.0.1:{server.server_port}/network.html?test")
            verify_network(page, web.parent / "sandbox" / "drop.so")
            page.goto(f"http://127.0.0.1:{server.server_port}/timeline.html?test")
            verify_timeline(page, web.parent / "sandbox" / "drop.so")
            assert not errors, errors
            browser.close()
            if not result.startswith("PASS") or "10000 paired replay steps" not in result:
                raise SystemExit(1)
    finally:
        server.shutdown()
