"""Run the pinned MikkTSpace reference on the same triangle corners as Blood."""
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
source = (web/"NormalTangentTest.gltf").read_bytes()
binary = (web/"NormalTangentTest0.bin").read_bytes()
shader = (web/"frames.wgsl").read_bytes()
plan = c.CDLL("./libreader.so").frame_plan
plan.argtypes = [c.c_void_p,c.c_size_t]*4
host = c.CDLL("./sample.so")
host.draw_frames.argtypes = [c.c_void_p,c.c_void_p,c.c_uint,c.c_char_p,c.c_void_p]
host.draw_frames.restype = host.end_colors.restype = None
reference = c.CDLL("./reference.so").reference
reference.argtypes = [c.c_int,c.c_void_p,c.c_void_p]
vertices = np.empty((23322,12),np.float32)
ops = np.zeros((12,8),np.uint32)
normal = np.array(Image.open("NormalTangentTest_Normal.png").convert("RGBA"))
assert normal.shape==(2048,2048,4)
(web/"normal.rgba").write_bytes(normal.tobytes())


def render():
    data = vertices.tobytes()+normal.tobytes()
    result = np.empty((384,384,4),np.uint8)
    host.draw_frames(ops.ctypes.data,data,len(data),shader,result.ctypes.data)
    return result


def imported(transform):
    doc = json.loads(source)
    assert "TANGENT" not in doc["meshes"][0]["primitives"][0]["attributes"]
    if transform:
        doc["extensionsUsed"] = ["KHR_texture_transform"]
        doc["materials"][0]["normalTexture"]["extensions"] = {"KHR_texture_transform":transform}
    data = json.dumps(doc).encode()
    return plan(data,len(data),binary,len(binary),vertices.ctypes.data,vertices.size,ops.ctypes.data,len(ops))


def compare(name,transform):
    assert imported(transform)==len(vertices)
    expected = np.empty((len(vertices),4),np.float32)
    assert reference(len(vertices),vertices.ctypes.data,expected.ctypes.data)
    tangent = vertices[:,8:11]
    assert np.isfinite(vertices).all()
    assert abs(np.linalg.norm(tangent,axis=1)-1).max()<1e-5
    assert abs((vertices[:,4:7]*tangent).sum(axis=1)).max()<1e-5
    assert np.array_equal(vertices[:,11],expected[:,3])
    delta = np.linalg.norm(tangent-expected[:,:3],axis=1)
    print(name,"negative signs",sum(vertices[:,11]<0),"vector error p99/max",np.percentile(delta,99),delta.max())
    assert delta.max()<1e-5
    (web/f"{name}.vertices").write_bytes(vertices.tobytes())
    result = render()
    (web/f"{name}.pixels").write_bytes(result.tobytes())
    vertices[:,8:12] = expected
    ref = render()
    err = abs(result.astype(int)-ref)
    print(name,"reference render max / mean",err.max(),err.mean())
    assert err.max()<=2
    assert np.unique(result[:,:,0]).size>100
    return result


assert not imported(dict(scale=[0,1]))
host.begin_colors(0)
try:
    original = compare("original",None)
    mirrored = compare("mirrored",dict(scale=[-1,1],rotation=.35,offset=[1,0]))
    assert np.count_nonzero(original!=mirrored)>10000
finally:
    host.end_colors()
(web/"index.html").write_text('<canvas width="768" height="384"></canvas><link rel="icon" href="data:,"><script type="module" src="frames.js"></script>')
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
