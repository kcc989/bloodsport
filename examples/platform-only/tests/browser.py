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
    page.keyboard.press("h")
    status("Hidden")
    page.keyboard.press("h")
    status("Visible")
    page.keyboard.press("f")
    status("Fullscreen")
    page.keyboard.press("f")
    status("Windowed")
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
    page.keyboard.press("h")
    page.keyboard.press("Escape")
    expect("Stopped")
    page.wait_for_function("() => !document.pointerLockElement")
    page.keyboard.press("l")
    page.keyboard.press("Space")
    assert page.evaluate("!document.pointerLockElement")
    assert page.locator("canvas").evaluate("el => el.style.cursor") == ""
    expect("Stopped")
    page.evaluate("""async () => {
        const {attach, capabilities} = await import("./host.js");
        const el = document.querySelector("canvas");
        el.style.cursor = "crosshair";
        const host = attach(el, () => {});
        const words = host.metrics();
        if (!capabilities(el).display || words.length !== 12 || words[0] !== -1 ||
            words[2] !== screen.width || words[5] !== el.clientWidth ||
            words[7] !== el.width || words[10]) throw Error("Bad display metrics");
        if (host.hideCursor(true) !== 1 || !host.metrics()[11]) throw Error("Cursor");
        host();
        host();
        if (el.style.cursor !== "crosshair" || host.metrics() !== null ||
            host.hideCursor(false) !== -1 || await host.fullscreen(true) !== -1)
            throw Error("Detached display controls");
    }""")
    other = browser.new_page(device_scale_factor=2)
    other.goto(page.url.rsplit("/", 1)[0] + "/host.js")
    other.evaluate("""async () => {
        const {attach} = await import('./host.js');
        const create = () => {
            const el = document.createElement("canvas");
            el.tabIndex = 0;
            document.body.append(el);
            const events = [];
            const host = attach(el, e => events.push(e), {width:160,height:90,high_dpi:true});
            return {el, events, host};
        };
        const a = create(), b = create();
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        if (a.host.metrics()[7] !== 320 || b.host.metrics()[8] !== 180) throw Error("Backing scale");
        a.el.focus();
        a.host();
        if (a.el.width !== 300 || a.el.style.width !== "") throw Error("Canvas restore");
        const count = a.events.length;
        b.el.focus();
        if (a.events.length !== count || !b.host.metrics()[9]) throw Error("Event routing");
        b.host();
    }""")
    other.close()
    assert not errors, errors
    browser.close()
