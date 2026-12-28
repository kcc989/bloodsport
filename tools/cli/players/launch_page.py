#!/usr/bin/env python3
"""Observe the real launch page with keyboard, focus, pointer and touch inputs."""
from base64 import b64decode
from io import BytesIO
import sys
from PIL import Image

import launch_shared
from browser import play


def position(png):
    with Image.open(BytesIO(png)) as image:
        w, h = image.size
        rows = [y for y in range(h) if image.getpixel((w // 2, y))[1] > 105]
        if not rows:
            return "missing"
        center = (rows[0] + rows[-1]) / (2*h)
        if .78 < center < .88:
            return "ground"
        return "air" if .06 < center < .62 else "other"


def setup(page):
    page.wait_for_function("() => +document.querySelector('output').dataset.tick > 0")


def step(page, action, shared=False):
    canvas, status = page.locator("canvas"), page.locator("output")
    def tick():
        return int(status.get_attribute("data-tick"))
    def wait_ticks(n):
        page.wait_for_function("n => +document.querySelector('output').dataset.tick >= n", arg=n)
    if action == "space":
        page.keyboard.press("Space")
    elif action == "pause":
        page.locator("h1").click()
    elif action == "resume":
        page.keyboard.press("Tab")
    elif action == "click":
        canvas.click()
    elif action == "tap":
        canvas.tap()
    elif action == "stop":
        page.get_by_role("button").click()
    elif action != "settle":
        sys.exit("unsupported input")
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(1))))")
    start = tick()
    if action in ("settle", "resume"):
        wait_ticks(start + 110)
    elif status.inner_text().startswith("Tick "):
        wait_ticks(start + 12)
    else:
        page.wait_for_timeout(150)
    text = status.inner_text()
    state = "Running" if text.startswith("Tick ") else text
    png = b64decode(canvas.evaluate("el => el.toDataURL().split(',')[1]")) if shared or state == "Running" else None
    if shared:
        return launch_shared.observe(action, state, position(png)), lambda path: path.write_bytes(png)
    values = {"scene.status": state, "scene.advancing": tick() > start,
              "scene.position": position(png) if state == "Running" else "inactive"}
    return values


def main(shared=False):
    if not shared:
        return play("interactive-platform", "launch.visible.v1", setup, step, (800, 600))

    def checkpoint(page, action):
        launch_shared.validate(action, page.locator("output").inner_text() == "Paused")
        return step(page, action, shared=True)

    play("interactive-platform", launch_shared.SCHEMA, setup, checkpoint, (800, 600),
         provenance=launch_shared.browser_provenance, interactive=True)
