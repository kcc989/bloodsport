"""Run against proof.sh web with Playwright and Chromium installed."""
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page(has_touch=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:" + os.getenv("PORT", "8080"))

    def expect(value):
        page.get_by_text(value, exact=True).wait_for(timeout=4000)
        print(value)

    expect("Presses 0 · Releases 0")
    page.keyboard.down("Space")
    page.keyboard.down("Space")
    expect("Presses 1 · Releases 0")
    page.keyboard.up("Space")
    expect("Presses 1 · Releases 1")
    page.keyboard.press("Space")
    expect("Presses 2 · Releases 2")
    page.keyboard.down("Space")
    page.locator("h1").click()
    expect("Presses 3 · Releases 3")
    page.keyboard.up("Space")
    page.locator("canvas").click()
    def status(fragment):
        page.wait_for_function("s => document.querySelector('#status').textContent.includes(s)",
                               arg=fragment, timeout=4000)
        print(page.locator("#status").inner_text())

    status("Active")
    page.keyboard.press("l")
    status("Locked")
    page.mouse.move(50, 50)
    page.mouse.move(80, 75)
    page.wait_for_function("() => /Travel [1-9]/.test(document.querySelector('#status').textContent)")
    page.keyboard.press("u")
    status("Free")
    page.locator("canvas").tap()
    status("Touches 1")
    page.set_viewport_size({"width": 400, "height": 600})
    status("368×192")
    page.locator("h1").click()
    status("Paused")
    page.locator("canvas").click()
    status("Active")
    page.keyboard.press("l")
    status("Locked")
    page.keyboard.press("Escape")
    expect("Stopped")
    page.wait_for_function("() => !document.pointerLockElement")
    page.keyboard.press("l")
    page.keyboard.press("Space")
    assert page.evaluate("!document.pointerLockElement")
    expect("Stopped")
    assert not errors, errors
    browser.close()
