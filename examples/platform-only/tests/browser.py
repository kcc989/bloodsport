"""Run against proof.sh web with Playwright and Chromium installed."""
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page()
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
    page.keyboard.press("Escape")
    expect("Stopped")
    browser.close()
