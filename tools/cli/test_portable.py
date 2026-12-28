"""Opt-in browser and Linux proof with all application sources outside the SDK."""
from base64 import b64decode
import argparse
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


def exercise(browser, name, module, symbol, kit=None):
    with tempfile.TemporaryDirectory() as temp:
        def cli(*args):
            return subprocess.check_output([CLI, *args], cwd=temp, text=True)

        cli("new", name, "--template", name, *(["--kit", kit] if kit else []))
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
                content = Path(temp) / name / "web/content.json"
                saved = json.loads(content.read_text())
                content.write_text(json.dumps(dict(saved, snapshot="old")))
                page.keyboard.press("r")
                canvas = page.locator("canvas")
                page.wait_for_function("() => !!document.querySelector('canvas').dataset.rejected")
                assert canvas.get_attribute("data-content") is None
                saved["fields"]["scale"] = .5
                content.write_text(json.dumps(saved))
                page.keyboard.press("r")
                page.wait_for_function("() => document.querySelector('canvas').dataset.content === '1'")
                assert canvas.get_attribute("data-rejected") is None
                if name == "physics":
                    visible(page, 320, .78, .88)
                else:
                    visible(page, 160, .35, .65)
                # Compare motion with and without a mid-flight checkpoint replacement.
                def controlled(change):
                    page.goto(url + "?controlled=1")
                    page.wait_for_function("() => !!window.bloodsport")
                    if name == "graphics":
                        page.mouse.move(120, 170)
                    result = []
                    for i in range(14):
                        if name == "physics" and i == 8:
                            page.keyboard.press("Space")
                        cmd = dict(steps=8 if name == "physics" else 1)
                        if i == 10 and change:
                            cmd["content"] = saved
                        result.append(page.evaluate("cmd => window.bloodsport.step(cmd)", cmd))
                    return result
                base = controlled(False)
                changed = controlled(True)
                for a, b in zip(base, changed):
                    assert (a["x"],a["y"],a["tick"]) == (b["x"],b["y"],b["tick"])
                assert abs(changed[-1]["radius"] * 2 - base[-1]["radius"]) < .001
                if name == "physics":
                    assert changed[-1]["y"] < changed[7]["y"] - 50
                assert not errors, errors
                print(name, browser.version, "passed")
            finally:
                host.terminate()
                page.close()
        options = ["explore", "--project", name]
        result = json.loads(cli(*options, "--seed", "9", "--steps", "12", "--cases", "1"))
        assert result["cases"][0]["renderer"]
        if name == "graphics":
            config = Path(temp) / name / "bloodsport.json"
            data = json.loads(config.read_text())
            data["explorer"]["ranges"]["x"] = [0, 400]
            config.write_text(json.dumps(data))
            commands = [dict(steps=1, move=[x, 150]) for x in (100, 200, 300, 500)]
            (Path(temp) / "bad.json").write_text(json.dumps(commands))
            for filename, dest in (("bad.json", "failure"), ("failure/reduced.json", "again")):
                run = subprocess.run([CLI, *options, "--inputs", filename, "--on-failure", dest],
                                     cwd=temp, stdout=subprocess.PIPE)
                assert run.returncode == 1
                report = json.loads(run.stdout)
                assert report["failure"]["stream"] == "x" and report["reduced_length"] == 1
                assert json.loads((Path(temp) / dest / "reduced.json").read_text()) == commands[-1:]
            repro = json.loads(cli("reproduce", "--project", name, "--bundle", "failure",
                                   "--output", "native.json"))
            assert repro["reproduced"] and repro["difference"] is None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, help="trusted host source kit")
    args = parser.parse_args()
    kit = args.kit.resolve(strict=True) if args.kit else None
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        exercise(browser, "graphics", "draw", "draw_frame", kit)
        exercise(browser, "physics", "scene", "launch_frame", kit)
        browser.close()
