"""Opt-in browser and Linux proof with all application sources outside the SDK."""
from base64 import b64decode
import ctypes
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import monotonic

from PIL import Image
from playwright.sync_api import sync_playwright

CLI = Path(__file__).resolve().with_name("bloodsport")


def visible(page, x, low, high):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        data = page.locator("canvas").evaluate("el => el.toDataURL().split(',')[1]")
        with Image.open(BytesIO(b64decode(data))) as image:
            w, h = image.size
            if w < 300 or h < 100:
                continue
            rows = [y for y in range(h) if image.getpixel((x * w // 640, y))[1] > 105]
            if rows and low < (rows[0] + rows[-1]) / (2 * h) < high:
                return
    raise AssertionError(page.locator("body").inner_text())


def exercise(browser, name, module, symbol):
    with tempfile.TemporaryDirectory() as temp:
        def cli(*args):
            return subprocess.check_output([CLI, *args], cwd=temp, text=True)

        cli("new", name, "--template", name)
        assert json.loads(cli("doctor", "--project", name))["ok"]
        cli("check", "--project", name)
        cli("test", "--project", name)
        cli("build", "--project", name, "--output", "dist")
        out = Path(temp) / "dist"
        assert (out / (module + ".wasm")).read_bytes()[:4] == b"\0asm"
        assert (out / "LICENSE").is_file()
        cli("build", "--target", "native", "--project", name, "--output", "linux")
        lib = Path(temp) / "linux"
        assert symbol in (lib / (module + ".h")).read_text()
        assert getattr(ctypes.CDLL(str(lib / ("lib" + module + ".so"))), symbol)
        with subprocess.Popen([CLI, "run", "--project", name], cwd=temp,
                              text=True, stdout=subprocess.PIPE) as host:
            page = browser.new_page(viewport={"width": 640, "height": 400})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                url = host.stdout.readline().strip()
                assert url.startswith("http://127.0.0.1:")
                page.goto(url)
                assert page.request.get(url + "bloodsport.json").status == 404
                if name == "physics":
                    page.wait_for_function("() => +document.querySelector('output').dataset.tick > 60")
                    visible(page, 320, .78, .88)
                    page.keyboard.press("Space")
                    visible(page, 320, .08, .44)
                else:
                    visible(page, 320, .35, .65)
                    page.mouse.move(160, 200)
                    visible(page, 160, .35, .65)
                assert not errors, errors
                print(name, browser.version, "passed")
            finally:
                host.terminate()
                page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        exercise(browser, "graphics", "draw", "draw_frame")
        exercise(browser, "physics", "scene", "launch_frame")
        browser.close()
