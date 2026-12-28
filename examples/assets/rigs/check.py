"""Compare native sampled records with both compute palette layouts."""
from pathlib import Path
from playwright.sync_api import sync_playwright

source = Path(__file__).resolve().parents[2] / "skin"
names = ["man", "figure", "transfer", "fox0", "fox1", "fox2", "tree10", "tree923"]
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
        "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
    ])
    page = browser.new_page()
    base = "http://127.0.0.1/"
    page.route("**/*", lambda route: route.abort())
    page.route(base, lambda route: route.fulfill(body="<html></html>", content_type="text/html"))
    for name in names:
        page.route(base+name+".bin", lambda route: route.fulfill(path=Path(route.request.url.split("/")[-1])))
    for name in ("parity.js", "parity.wgsl"):
        page.route(base+name, lambda route: route.fulfill(path=source/route.request.url.split("/")[-1]))
    page.goto(base)
    print(browser.version, page.evaluate("async names => (await import('./parity.js')).compareRecords(names)", names))
    browser.close()
