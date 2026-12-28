import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from markers import validate
from io import BytesIO
from PIL import Image, ImageChops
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
    for bad in ['[{"time":0,"id":-1}]','[{"time":0,"id":1,"id":3}]',
                '[{"time":0.7,"id":1},{"time":0,"id":1}]','[{"time":NaN,"id":2}]',
                '[{"time":2,"id":1}]','[{"time":true,"id":false}]']:
        try:
            validate(bad,1)
        except ValueError:
            continue
        raise AssertionError(bad)
    for i,name in enumerate(["CesiumMan","RiggedFigure","Survey","Walk","Run"]):
        page.select_option("#model",name)
        stride = (22 if i<2 else 26)*4
        data = Path("web",(name if i<2 else "Fox")+".glb").read_bytes()
        rows = (c.c_float*(61*stride))()
        duration = native(data,len(data),i,1.0,rows,len(rows))
        assert duration>0 and rows[:stride]!=rows[16*stride:17*stride]
        browser_rows = page.evaluate("async () => Array.from((await import('./view.js')).snapshot())")
        assert max(abs(x-y) for x,y in zip(rows,browser_rows,strict=True)) < 1e-5
        assert page.locator("#time").text_content().endswith(f"/ {duration:.3f} s")
        assert page.locator("#count").text_content().startswith("0 /")
        slider("frame",16,"input")
        original = page.locator("canvas").screenshot()
        slider("weight",0,"change")
        delta = ImageChops.difference(Image.open(BytesIO(original)).convert("RGB"),
            Image.open(BytesIO(page.locator("canvas").screenshot())).convert("RGB"))
        changed = sum(max(rgb)>16 for rgb in delta.get_flattened_data())
        assert changed>100
        print(name,"changed pixels",changed)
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
        marks = validate(download.value.path().read_text(),duration)
        assert marks==[{"time":duration*f/60,"id":id} for f,id in [(16,8),(37,5)]]
        page.click("#play")
        page.wait_for_function("document.querySelector('#frame').value==='60'")
        print(name,duration,marks)
        if name=="Walk":
            assert marks==validate(Path(__file__).with_name("walk.json").read_text(),duration)
            page.locator("#list button").first.click()
            page.screenshot(path=Path(sys.argv[1]).with_name("walk.png"))
    page.select_option("#model","CesiumMan")
    assert page.locator("#count").text_content().startswith("2 /")
    page.locator("#list button").first.click()
    assert page.locator("#frame").input_value()=="16"
    page.screenshot(path=sys.argv[1])
    session = page.context.new_cdp_session(page)
    def batch():
        size = page.evaluate("""async () => {
            const {memoryBytes} = await import('./view.js');
            const model = document.querySelector('#model');
            for (let i=0;i<25;i++) {
                model.selectedIndex = i%5;
                model.dispatchEvent(new Event('change'));
            }
            return memoryBytes();
        }""")
        session.send("HeapProfiler.collectGarbage")
        return size, session.send("Runtime.getHeapUsage")
    samples = [batch() for _ in range(5)]
    print("WASM capacity and browser heap", samples)
    assert samples[0][0]==samples[-1][0]
    assert not errors,errors
    browser.close()
    server.shutdown()
