"""Drive normal controls and compare the complete rendered scenario traces."""
import json
import math
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

os.chdir(Path(__file__).resolve().parent)
reference = json.loads(Path("reference.json").read_text())


def serve(route):
    name = route.request.url.removeprefix("https://lab.test/") or "index.html"
    if name in ("index.html", "lab.mjs", "solver.wasm", "workshop.wasm"):
        mime = {"html":"text/html", "mjs":"text/javascript", "wasm":"application/wasm"}
        route.fulfill(body=Path(name).read_bytes(), content_type=mime[name.split(".")[-1]])
    else:
        route.abort()


with sync_playwright() as pw:
    host = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = host.new_page(viewport={"width": 1160, "height": 740})
    page.route("**/*", serve)
    page.goto("https://lab.test/")
    page.wait_for_function("typeof window.workshopTrace === 'function'")
    page.locator("#play").click()
    for index, (name, tick) in enumerate([("barrier", 158), ("turn", 216)]):
        brake, turn, barrier, expected = reference[index]
        if index:
            page.locator("#brake").fill(str(brake))
            page.locator("#turn").fill(str(turn))
            page.locator("#gate").click()
        page.locator("#time").fill(str(tick))
        assert page.locator("#gate").get_attribute("aria-pressed") == str(barrier).lower()
        assert page.locator("#counter").text_content() == f"60 Hz     {tick+1} / 240"
        actual = page.evaluate("workshopTrace()")
        difference = max(abs(x-y) for a,b in zip(actual,expected,strict=True)
                         for x,y in zip(a,b,strict=True))
        assert difference < .0001
        distance = actual[89][0] - actual[59][0]
        assert abs(distance - (.350 if barrier else .725)) < .001
        peak = max(math.hypot(r[1], r[6]) for r in actual)
        assert abs(peak - (3 if barrier else 3.437)) < .002
        for r in actual:
            assert abs(math.hypot(r[9], r[10]-3) - 1) < .01
            assert abs(math.hypot(r[11]-r[9], r[12]-r[10]) - 1) < .01
        last = actual[-1]
        assert abs(last[8]-1) < .001 and last[5] > 1.8
        assert abs(actual[179][0]-5.14) < .002 if barrier else actual[179][0] > 7
        print(name, "brake", brake, "turn", turn, "stop", distance, "peak", peak,
              "final XZ", last[0], last[5],
              "maximum native / Chromium difference", difference)
        page.screenshot(path=f"chromium-{name}.png")
    host.close()
