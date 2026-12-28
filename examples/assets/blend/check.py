"""Independent glTF base color, binary depth and source-over checks."""
from copy import deepcopy
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

web = Path("web")
doc = json.loads(Path("CompareAlphaCoverage.gltf").read_bytes())
bin_data = Path("CompareAlphaCoverage.bin").read_bytes()
tex = np.array(Image.open("FurBaseColorAlpha.png").convert("RGBA"))
assert tex.shape==(1024,1024,4)
assert [doc["materials"][i].get("alphaMode","OPAQUE") for i in (0,2,3)]==["OPAQUE","MASK","BLEND"]
doc["meshes"].append(deepcopy(doc["meshes"][5]))
doc["materials"].append(deepcopy(doc["materials"][3]))
doc["meshes"][6]["primitives"][0]["material"]=4
for i,factor in zip((0,2,3,4),([.25,.45,.9,0],[.3,1,.1,1],[1,.06,.15,.72],[.04,.55,1,.64])):
    doc["materials"][i]["pbrMetallicRoughness"]["baseColorFactor"]=factor
json_data = json.dumps(doc).encode()
(web/"cards.json").write_bytes(json_data)
(web/"cards.rgba").write_bytes(tex.tobytes())
plan = c.CDLL("./libreader.so").blend_plan
plan.argtypes = [c.c_void_p,c.c_size_t]*3+[c.c_uint]+[c.c_void_p,c.c_size_t]*2
host = c.CDLL("./sample.so")
host.draw_blend.argtypes = [c.c_void_p,c.c_void_p,c.c_uint,c.c_char_p,c.c_char_p,c.c_void_p]
host.draw_blend.restype = host.end_colors.restype = None
ops = np.zeros((26,8),np.uint32)
data = np.zeros(192+tex.size,np.uint8)
data[192:] = tex.ravel()
common = (web/"card.wgsl").read_bytes()
shaders = [common+(web/(s+".wgsl")).read_bytes() for s in ("solid","over")]


def prepare(order,premul):
    ids = np.array(order,np.uint32)
    return plan(json_data,len(json_data),bin_data,len(bin_data),ids.ctypes.data,len(ids),premul,
                data.ctypes.data,48,ops.ctypes.data,26)


def reference(order):
    color = np.zeros((256,256,4))
    depth = np.ones((256,256))
    y,x = np.mgrid[:256,:256]+.5
    for index in [0,1,*order]:
        left,top,width,height,z = [(0,0,192,256,.9),(80,32,96,192,.2),
                                   (16,16,192,192,.7),(48,48,192,192,.4)][index]
        material = doc["materials"][[0,2,3,4][index]]
        factor = material["pbrMetallicRoughness"]["baseColorFactor"]
        u,v = (x-left-.0625)/width,(y-top-.0625)/height
        hit = (u>=0)&(v>=0)&(u<1)&(v<1)&(z<depth)
        pixel = tex[(v[hit]*1024).astype(int),(u[hit]*1024).astype(int)]/255
        rgb = pixel[:,:3]
        pixel[:,:3] = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
        pixel *= factor
        mode = material.get("alphaMode","OPAQUE")
        if mode=="BLEND":
            a = pixel[:,3:]
            pixel[:,:3] *= a
            color[hit] = pixel+color[hit]*(1-a)
        else:
            keep = pixel[:,3]>=(material.get("alphaCutoff",.5) if mode=="MASK" else 0)
            pixel[:,3] = 1
            hit[hit] = keep
            color[hit] = pixel[keep]
            depth[hit] = z
        color = np.rint(color*255)/255
    return np.rint(color*255).astype(np.uint8)


for bad in ([2],[2,2],[0,3],[4,3],[2,3,2]):
    assert not prepare(bad,0)
assert not prepare([2,3],2)
host.begin_colors(0)
frames = []
for i in range(4):
    order = [2,3] if i%2==0 else [3,2]
    assert prepare(order,i//2)==26
    image = np.empty((256,256,4),np.uint8)
    host.draw_blend(ops.ctypes.data,data.ctypes.data,data.size,*shaders,image.ctypes.data)
    expected = reference(order)
    error = abs(image.astype(int)-expected)
    print("blend",i,"mean/max RGBA error",error.mean(),error.max())
    assert error.max()<=3 and error.mean()<.5
    (web/f"{i}.native").write_bytes(image.tobytes())
    (web/f"{i}.expected").write_bytes(expected.tobytes())
    frames.append(image)
host.end_colors()
change = np.any(frames[0][:,:,:3]!=frames[1][:,:,:3],axis=2)
print("order-sensitive pixels",change.sum())
assert change.sum()>5000
assert np.count_nonzero((frames[0][:,:,3]>0)&(frames[0][:,:,3]<255))>1000
for a,b in zip(frames[:2],frames[2:]):
    assert abs(a.astype(int)-b).max()<=2

(web/"index.html").write_text('<canvas width="512" height="512"></canvas><link rel="icon" href="data:,"><script type="module" src="blend.js"></script>')
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page = browser.new_page()
    page.on("console",lambda msg: print(msg.text))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.wait_for_function("window.result!==undefined",timeout=60000)
    result = page.evaluate("window.result")
    assert result=="ok",result
    page.locator("canvas").screenshot(path=sys.argv[1])
    browser.close()
