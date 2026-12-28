"""Native offline import and reference frames for the installed SDK consumer."""
import ctypes as c
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
from statistics import median
import sys
from threading import Thread
from time import perf_counter

web = Path("web")
spec = [("CesiumMan",3273,14016), ("Fox",1728,1728), ("AnimatedMorphCube",24,36),
        ("MorphPrimitivesTest",21,72), ("MorphPrimitivesTest",9,24)]
lib = c.CDLL("./gallery.so")
span = [c.c_void_p,c.c_size_t]
lib.cook.argtypes = span+[c.c_uint]+span*3
lib.sample.argtypes = span*2+[c.c_uint]+span+[c.c_float]+span*2
lib.cook.restype = lib.sample.restype = c.c_uint
frames = 9
times = (c.c_float*frames)(*(i/(frames-1) for i in range(frames)))
serve = sys.argv[2:]==["--serve"]
items = []
for job,(source,n,m) in enumerate(spec):
    raw = Path(source+".glb").read_bytes()
    buf = (c.c_ubyte*(1<<20))()
    sizes = (c.c_uint*4)()
    tint = (c.c_float*4)()
    assert lib.cook(raw,len(raw),job,buf,len(buf),sizes,4,tint,4),source
    mesh,clip,morph,image = sizes
    payload = bytes(buf[:sum(sizes)])
    a = payload[:mesh]
    b = payload[mesh:mesh+clip+morph]
    assert bool(clip)==(job<2) and b[64:68]==(b"CLP1" if job<2 else b"MRP1")
    (web/f"{job}.mesh").write_bytes(a)
    (web/f"{job}.motion").write_bytes(b)
    texture = None
    if image:
        data = payload[-image:]
        texture = sha256(data).hexdigest()+".image"
        (web/texture).write_bytes(data)
    weight = 0.8 if job<2 else 1.0
    items.append(dict(weight=weight,n=n,m=m,texture=texture,tint=list(tint)))
    vertices = (c.c_float*(frames*n*8))()
    ids = (c.c_uint*m)()
    costs = []
    if job<2:
        assert lib.sample(a,len(a),b,len(b),job,times,frames,0.0,vertices,frames*n,ids,m)
        assert bytes(vertices)==bytes(vertices)[:n*32]*frames
    assert not lib.sample(a,len(a),b,len(b),job,times,frames,weight,vertices,frames*n-1,ids,m)
    for _ in range(9):
        start = perf_counter()
        assert lib.sample(a,len(a),b,len(b),job,times,frames,weight,vertices,frames*n,ids,m)
        costs.append((perf_counter()-start)*1000)
    assert vertices[:n*8]!=vertices[4*n*8:5*n*8],source
    if not serve: (web/f"{job}.ref").write_bytes(bytes(vertices)+bytes(ids))
    print(source,list(sizes),list(tint),"native median ms",median(costs),flush=True)
assert items[3]["texture"]==items[4]["texture"] and items[3]["texture"]
(web/"jobs.json").write_text(json.dumps(items))
with ThreadingHTTPServer(("127.0.0.1",8028 if serve else 0),partial(SimpleHTTPRequestHandler,directory=web)) as server:
    if serve:
        print("http://127.0.0.1:8028/",flush=True)
        server.serve_forever()
    from PIL import Image,ImageChops
    from playwright.sync_api import sync_playwright
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/chromium",args=[
            "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
            "--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width":1230,"height":738})
        errors = []
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(f"http://127.0.0.1:{server.server_port}/?test")
        page.wait_for_function("window.ready || window.failure")
        assert page.evaluate("window.ready"),errors
        print("Browser",page.evaluate("window.metrics"))
        def shots():
            return [Image.open(BytesIO(canvas.screenshot())).convert("RGB") for canvas in page.locator("canvas").all()]
        before = shots()
        assert len(before)==5
        page.click("#next")
        page.wait_for_function("window.displayed === 4")
        after = shots()
        for a,b in zip(before,after):
            changed = sum(max(x)>16 for x in ImageChops.difference(a,b).get_flattened_data())
            assert changed>100,changed
            print("changed pixels",changed)
        page.screenshot(path=sys.argv[1])
        page.click("#blend")
        page.wait_for_function("window.blended===false")
        still = shots()
        assert still[:2]==before[:2] and still[2:]==after[2:]
        page.click("#blend")
        page.wait_for_function("window.blended===true")
        assert shots()==after
        assert not errors,errors
        page.evaluate("window.release()")
        browser.close()
    server.shutdown()
