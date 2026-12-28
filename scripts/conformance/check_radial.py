"""Run installed native and browser probes on a loopback-only static server."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread

from playwright.sync_api import sync_playwright

import radial
import rope
import spring


def main():
    project = Path(__file__).resolve().parent
    library = project / "libtrace.so"
    web = project / "web"
    # The existing client checkers load drop.wasm relative to the document.
    shutil.copyfile(web / "app.wasm", web / "drop.wasm")
    (web / "index.html").write_text("<!doctype html><title>Radial checks</title>")
    subprocess.run([sys.executable, project / "radial.py", library], check=True)
    handler = partial(SimpleHTTPRequestHandler, directory=str(web))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"))
            try:
                page = browser.new_page()
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                for probe in (spring, rope, radial):
                    probe.browser(page, library)
                print("Verified installed physics on Chromium", browser.version)
            finally:
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
