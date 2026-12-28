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
lib.retain_clip.argtypes = span*2+[c.c_uint]+span
lib.retain_clip.restype = c.c_uint64
lib.release_clip.argtypes = [c.c_uint64]
lib.release_clip.restype = None
lib.sample.argtypes = [c.c_uint64]+span+[c.c_float]+span
lib.cook.restype = lib.sample.restype = c.c_uint
frames = 11
times = (c.c_float*frames)(*(i/(frames-1) for i in range(frames)))
serve = sys.argv[2:]==["--serve"]
def rss_kib():
    return int(Path("/proc/self/status").read_text().split("VmRSS:")[1].split()[0])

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
    key = lib.retain_clip(a,len(a),b,len(b),job,ids,m)
    assert key
    assert not lib.sample(key,times,frames,1.1,vertices,frames*n)
    assert not lib.sample(key,(c.c_float*1)(float('nan')),1,weight,vertices,n)
    if job<2:
        assert lib.sample(key,times,frames,0.0,vertices,frames*n)
        assert bytes(vertices)==bytes(vertices)[:n*32]*frames
    assert not lib.sample(key,times,frames,weight,vertices,frames*n-1)
    assert lib.sample(key,times,frames,weight,vertices,frames*n)
    assert vertices[:n*8]!=vertices[5*n*8:6*n*8],source
    low = [min(vertices[i::8]) for i in range(3)]
    high = [max(vertices[i::8]) for i in range(3)]
    center = [(x+y)/2 for x,y in zip(low,high)]
    scale = [3.6,2.1,1.48,1.8,1.8][job]/max(y-x for x,y in zip(low,high))
    items[-1].update(center=center,scale=scale)
    if not serve:
        (web/f"{job}.ref").write_bytes(bytes(vertices)+bytes(ids))
        if job == 0:
            for count in (1,10,50):
                output = (c.c_float*(count*n*8))()
                phases = (c.c_float*count)()
                costs = []
                for frame in range(110):
                    for i in range(count): phases[i] = (frame/119+i/count)%1
                    if frame==10: resident = rss_kib()
                    start = perf_counter()
                    assert lib.sample(key,phases,count,weight,output,count*n)
                    if frame>=10: costs.append((perf_counter()-start)*1000)
                assert len({output[i*n*8] for i in range(count)})>count//2
                costs.sort()
                print("native",count,"output bytes",c.sizeof(output),"ms p50/p95/p99",
                      median(costs),costs[94],costs[98],"RSS KiB",resident,rss_kib(),flush=True)
    lib.release_clip(key)
    assert not lib.sample(key,times,frames,weight,vertices,frames*n)
assert items[3]["texture"]==items[4]["texture"] and items[3]["texture"]
(web/"jobs.json").write_text(json.dumps(items))
if sys.argv[2:]==["--native"]:
    from native import capture
    capture(lib, items, Path(sys.argv[1]).with_name("gallery-native.png"))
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
        page.on("console",lambda msg:print(msg.text,flush=True))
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
        page.wait_for_function("window.displayed === 0.5")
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
        page.click("#play")
        page.wait_for_function("window.metrics.draws>=12")
        page.click("#play")
        assert page.evaluate("window.displayed !== 0.5")
        assert shots()!=after
        page.evaluate("""()=>{const s=document.querySelector("input");
            for(const v of [0.1,0.5,0.7,0.0371]) {s.value=v;s.dispatchEvent(new Event("input"));}}""")
        page.wait_for_function("window.displayed===0.0371")
        assert shots()!=before
        assert not page.evaluate("window.failure")
        assert not errors,errors
        page.evaluate("window.release()")
        browser.close()
    server.shutdown()
