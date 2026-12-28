import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread

from playwright.sync_api import sync_playwright

native = c.CDLL("./view.so").sample_graph
native.argtypes = [c.c_void_p,c.c_size_t,c.c_uint,c.c_float,c.c_void_p,c.c_size_t]
native.restype = c.c_float
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium")
    page = browser.new_page(viewport={"width":1140,"height":760})
    errors = []
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.wait_for_function("document.querySelector('#time').value.includes(' s')")
    def slider(name,value,event):
        page.locator("#"+name).evaluate("(e,a)=>{e.value=a[0];e.dispatchEvent(new Event(a[1]))}",[value,event])
    for i,name in enumerate(["CesiumMan","RiggedFigure"]):
        page.select_option("#model",name)
        data = Path("web",name+".glb").read_bytes()
        rows = (c.c_float*(61*88))()
        duration = native(data,len(data),i,1.0,rows,len(rows))
        assert duration>0 and rows[:88]!=rows[16*88:17*88]
        assert page.locator("#time").text_content().endswith(f"/ {duration:.3f} s")
        assert page.locator("#count").text_content().startswith("0 /")
        slider("frame",16,"input")
        original = page.locator("canvas").screenshot()
        slider("weight",0,"change")
        assert page.locator("canvas").screenshot()!=original
        slider("weight",100,"change")
        assert page.locator("canvas").screenshot()==original
        for f,id in [(37,5),(16,8),(16,9)]:
            slider("frame",f,"input")
            page.fill("#id",str(id))
            page.click("#add")
        assert page.locator("#status").text_content().endswith("8, 9")
        page.get_by_text("Remove").nth(1).click()
        with page.expect_download() as download:
            page.click("#export")
        marks = json.loads(download.value.path().read_text())
        assert marks==[{"time":duration*f/60,"id":id} for f,id in [(16,8),(37,5)]]
        page.click("#play")
        page.wait_for_function("document.querySelector('#frame').value==='60'")
        print(name,duration,marks)
    page.select_option("#model","CesiumMan")
    assert page.locator("#count").text_content().startswith("2 /")
    page.locator("#list button").first.click()
    assert page.locator("#frame").input_value()=="16"
    page.screenshot(path=sys.argv[1])
    capacities = page.evaluate("""async () => {
        const {memoryBytes} = await import('./view.js');
        const model = document.querySelector('#model');
        const sizes = [];
        for (let i=0;i<32;i++) {
            model.selectedIndex = i%2;
            model.dispatchEvent(new Event('change'));
            sizes.push(memoryBytes());
        }
        return sizes;
    }""")
    print('WASM bytes', capacities)
    assert capacities[4]==capacities[-1]
    assert not errors,errors
    browser.close()
    server.shutdown()
