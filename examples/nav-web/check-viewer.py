"""Run the user-facing browser app after viewer.sh."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import shutil
from playwright.sync_api import sync_playwright

folder = Path(__file__).resolve().parents[2]/"target/nav-viewer"
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    errors=[]
    page.on("pageerror",lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.wait_for_function("document.querySelector('output').textContent.includes('frame')",timeout=10000)
    assert not errors,errors
    page.get_by_text("Pause").click()
    page.get_by_role("button",name="Restart").click()
    status=page.locator("output")
    assert "0 turns" in status.inner_text()
    page.select_option("#cost","20")
    assert "· 0 turns" not in status.inner_text()
    page.check("#barrier")
    assert "Mesh 2" in status.inner_text()
    page.uncheck("#portals")
    for layer in ("3","4"):
        page.select_option("#layer",layer)
        stats=page.evaluate("""async ()=>{
          const viewer=await import("./viewer.mjs");
          const start=performance.now();
          const stats=viewer.simulate(960);
          return {...stats,mean:(performance.now()-start)/960};
        }""")
        print(layer, status.inner_text(), stats)
        assert stats["missing"]==0 and stats["arrivals"]>=6
        if layer=="4":
            assert "0 turns" in status.inner_text()
    page.check("#retain")
    page.select_option("#layer","3")
    stats=page.evaluate("async ()=> (await import('./viewer.mjs')).simulate(960)")
    print("retained",stats)
    assert stats["missing"]==0 and stats["arrivals"]>=6
    page.uncheck("#barrier")
    page.select_option("#cost","1")
    assert "· 0 turns" in status.inner_text()
    assert "Mesh 3" in status.inner_text()
    page.get_by_text("Resume").click()
    page.wait_for_function("document.querySelector('output').textContent.includes('frame 2')",timeout=5000)
    page.goto("about:blank")
    assert not errors,errors
    browser.close()
    server.shutdown()
