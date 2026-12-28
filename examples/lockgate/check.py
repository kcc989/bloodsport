from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import shutil
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    result=page.evaluate("""async ()=>{
      const app=await import("./app.mjs");
      const native=async name=>new Float32Array(await (await fetch(name)).arrayBuffer());
      function diff(a,b){
        if(a.length!==b.length)throw Error("different lengths");
        let max=0;
        for(let i=0;i<a.length;i++)max=Math.max(max,Math.abs(a[i]-b[i]));
        return max;
      }
      const t=performance.now(),pcm=app.mix(12,1).slice(),ms=performance.now()-t;
      const reference=await native("native.bin"),sound=await native("native.pcm");
      const metrics=await (await fetch("metrics.json")).json();
      return {trace:diff(app.trace,reference),pcm:diff(pcm,sound),
        sameInput:diff(app.mix(12,1,reference),sound),metrics:diff(metrics,app.report),
        orientation:diff(pcm,app.mix(12,-1)),report:app.report,elapsed:app.elapsed,ms};
    }""")
    print(result)
    assert result["trace"]<1e-4 and result["pcm"]<1e-5 and result["metrics"]<1e-4
    assert result["sameInput"]==0 and result["orientation"]>.01
    assert result["report"][6:8]==[4,4]
    page.evaluate("document.querySelector('audio').play()")
    page.wait_for_function("document.querySelector('audio').currentTime>.1")
    page.evaluate("document.querySelector('audio').pause();document.querySelector('audio').currentTime=5")
    page.wait_for_function("document.getElementById('status').textContent.includes('1 held')")
    page.evaluate("document.querySelector('audio').currentTime=8")
    page.check("#flip")
    page.click("#render")
    page.wait_for_function("document.querySelector('audio').currentTime>=8")
    page.evaluate("document.querySelector('audio').currentTime=19.99")
    page.wait_for_function("document.getElementById('status').textContent.includes('4/4 arrived')")
    assert not errors,errors
    browser.close()
    server.shutdown()
