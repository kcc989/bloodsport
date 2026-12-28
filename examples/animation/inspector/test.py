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
external = c.CDLL("./view.so").sample_external
external.argtypes = [c.c_void_p,c.c_size_t]+native.argtypes
external.restype = c.c_float
authored = c.CDLL("./view.so").sample_program
authored.argtypes = [c.c_void_p,c.c_size_t]+external.argtypes
authored.restype = c.c_float
ease = Path("web/ease.json").read_bytes()
expected = {}
eased = {}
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
        stem = name if i<2 else "Fox"
        doc = Path("web",stem+".gltf").read_bytes()
        bin_data = Path("web",stem+".bin").read_bytes()
        other = (c.c_float*len(rows))()
        def load(meta,payload):
            return external(meta,len(meta),payload,len(payload),i,1.0,other,len(other))
        assert load(doc,bin_data)==duration and bytes(rows)==bytes(other)
        assert load(doc,bin_data[:-1])==0
        assert load(doc.replace(b".bin",b".bad"),bin_data)==0
        assert load(doc[:len(doc)//2],bin_data)==0
        expected[name] = rows[:]
        assert duration>0 and rows[:stride]!=rows[16*stride:17*stride]
        browser_rows = page.evaluate("async () => Array.from((await import('./view.js')).snapshot())")
        assert max(abs(x-y) for x,y in zip(rows,browser_rows,strict=True)) < 1e-5
        def evaluate(program):
            return authored(program,len(program),data,len(data),None,0,i,.5,other,len(other))
        assert evaluate(ease)==duration
        eased[name]=other[:]
        assert native(data,len(data),i,.5,other,len(other))==duration
        assert max(abs(x-y) for x,y in zip(other,eased[name],strict=True))>1e-4
        for bad in [b"",b"x"*4097,ease.replace(b'"schema": 1',b'"schema": 2'),
                    ease.replace(b'"layer": 2',b'"layer": 3'),
                    ease.replace(b'"mask": null',b'"mask": 0'),
                    ease.replace(b'"parameter": 0',b'"parameter": 4'),
                    json.dumps({"schema":1,"ops":json.loads(ease)["ops"]*9}).encode()]:
            assert evaluate(bad)==0
        page.select_option("#graph","Ease in")
        slider("weight",50,"change")
        def current():
            return page.evaluate("async () => Array.from((await import('./view.js')).snapshot())")
        assert max(abs(x-y) for x,y in zip(current(),eased[name],strict=True))<1e-5
        page.select_option("#graph","Blend")
        slider("weight",100,"change")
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
    page.goto(f"http://127.0.0.1:{server.server_port}/?external")
    page.wait_for_function("document.querySelector('#time').value.includes(' s')")
    for name,values in expected.items():
        page.select_option("#model",name)
        sampled = page.evaluate("async () => Array.from((await import('./view.js')).snapshot())")
        assert max(abs(x-y) for x,y in zip(values,sampled,strict=True)) < 1e-5
    slider("weight",50,"change")
    def upload(data):
        page.set_input_files("#file",dict(name="example.json",mimeType="application/json",buffer=data))
    upload(ease)
    page.get_by_text("Loaded local graph").wait_for()
    before=current()
    assert max(abs(x-y) for x,y in zip(before,eased["Run"],strict=True))<1e-5
    upload(ease.replace(b'"layer": 2',b'"layer": 4'))
    page.get_by_text("Invalid graph",exact=False).wait_for()
    assert page.locator("#graph").input_value()=="Custom" and current()==before
    page.select_option("#model","CesiumMan")
    assert max(abs(x-y) for x,y in zip(current(),eased["CesiumMan"],strict=True))<1e-5
    # Author a masked blend, then round-trip it via the public graph loader.
    page.select_option("#model","Run")
    page.select_option("#graph","Blend")
    slider("weight",100,"change")
    slider("frame",32,"input")
    for node,amount in [(6,100),(7,0),(15,50)]:
        page.select_option("#node",str(node))
        slider("influence",amount,"input")
        page.click("#apply")
        assert page.locator("#message").inner_text()=="Compiled local mask"
    masked = current()
    with page.expect_download() as download:
        page.click("#saveGraph")
    graph = download.value.path().read_bytes()
    manifest = json.loads(graph)
    assert manifest==json.loads(Path(__file__).with_name("fox-mask.json").read_text())
    page.screenshot(path=Path(sys.argv[1]).with_name("mask.png"))
    page.click("#inherit")
    assert current()!=masked
    upload(graph)
    page.get_by_text("Loaded local graph").wait_for()
    assert current()==masked
    page.select_option("#model","Walk")
    assert page.locator("#graph").input_value()=="Custom"
    page.select_option("#model","CesiumMan")
    assert page.locator("#graph").input_value()=="Blend"
    upload(graph)
    page.get_by_text("Invalid graph",exact=False).wait_for()
    assert current()==expected["CesiumMan"]
    page.select_option("#model","Run")
    page.select_option("#graph","Custom")
    assert current()==masked
    for bad_rules in [manifest["rules"]*2,[{"node":26,"row":0,"weight":1}],
                      [{"node":0,"row":1,"weight":1}],[{"node":0,"row":0,"weight":1.01}]]:
        invalid = json.dumps(dict(manifest,rules=bad_rules)).encode()
        assert evaluate(invalid)==0
    assert evaluate(graph)==duration
    # Compare native GLB and browser external-buffer sampling at the same weight.
    slider("weight",50,"change")
    assert max(abs(x-y) for x,y in zip(current(),other,strict=True))<1e-5
    # All excluded root branches stay at the first pose. The right hand and
    # tail tip move. This distinguishes real masks from display-only coloring.
    for j in [3,4,5,18,19,20,21,22,23,24,25]:
        for f in range(61):
            at=(26*f+j)*4
            assert masked[at:at+3]==masked[4*j:4*j+3]
    for j in [11,17]:
        assert any(abs(masked[(26*f+j)*4+k]-masked[4*j+k])>.01 for f in range(61) for k in range(3))
    print("Verified subtree overrides, exclusions, rig binding and graph round trip")
    print("Verified external skin parity", list(expected))
    assert not errors,errors
    browser.close()
    server.shutdown()
