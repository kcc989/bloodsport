"""Compare imported geometry and both renderers to independently decoded sample bytes."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from io import BytesIO
import struct
from pathlib import Path
import sys
from threading import Thread

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

web = Path("web")
source = (web/"TextureTransformTest.gltf").read_bytes()
binary = (web/"TextureTransformTest.bin").read_bytes()
shader = (web/"quad.wgsl").read_bytes()
plan = c.CDLL("./libreader.so").quad_plan
plan.argtypes = [c.c_void_p,c.c_size_t]*3+[c.c_uint]+[c.c_void_p,c.c_size_t]*2
host = c.CDLL("./sample.so")
host.draw_quad.argtypes = [c.c_void_p,c.c_void_p,c.c_uint,c.c_char_p,c.c_void_p]
host.draw_quad.restype = host.end_colors.restype = None
vertices = np.empty((6,4),np.float32)
ops = np.zeros((11,8),np.uint32)


def load(i,image,doc=source):
    return plan(doc,len(doc),binary,len(binary),image,len(image),i,vertices.ctypes.data,24,ops.ctypes.data,11)


def reference(i,rgba):
    doc = json.loads(source)
    prim = doc["meshes"][i]["primitives"][0]

    def values(k,n,dtype="<f4"):
        a = doc["accessors"][k]
        view = doc["bufferViews"][a["bufferView"]]
        return np.frombuffer(binary,dtype,a["count"]*n,view.get("byteOffset",0)).reshape(-1,n)

    pos = values(prim["attributes"]["POSITION"],3)[:,:2]
    uv = values(prim["attributes"]["TEXCOORD_0"],2)
    indices = values(prim["indices"],1,"<u4").ravel()
    t = doc["materials"][prim["material"]]["pbrMetallicRoughness"]["baseColorTexture"]["extensions"]["KHR_texture_transform"]
    angle = t.get("rotation",0)
    rot = np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])

    def transform(coords):
        return (coords*t.get("scale",[1,1]))@rot.T+t.get("offset",[0,0])

    expected = np.column_stack((pos,transform(uv)))[indices]
    np.testing.assert_allclose(vertices,expected,rtol=0,atol=2e-6)
    # All six quads are affine across their two triangles.
    xy = (np.arange(128)+.5)/128
    grid = np.stack(np.meshgrid(xy,xy),axis=-1)
    coords = uv[0]+grid[:,:,:1]*(uv[1]-uv[0])+grid[:,:,1:]*(uv[3]-uv[0])
    x,y = np.moveaxis(np.clip(transform(coords)*len(rgba)-.5,0,len(rgba)-1),-1,0)
    return sample(rgba,x,y)


def sample(rgba,x,y):
    colors = rgba.astype(float)/255
    rgb = colors[:,:,:3]
    colors[:,:,:3] = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    out = np.zeros((128,128,4))
    for row in [np.floor(y),np.floor(y)+1]:
        for col in [np.floor(x),np.floor(x)+1]:
            weight = (1-abs(x-col))*(1-abs(y-row))
            out += colors[row.astype(int).clip(max=len(rgba)-1),col.astype(int).clip(max=len(rgba)-1)]*weight[:,:,None]
    return np.rint(out*255).astype(np.uint8)


def multi(i):
    glb = (web/"MultiUVTest.glb").read_bytes()
    end = 20+struct.unpack_from("<I",glb,12)[0]
    doc = json.loads(glb[20:end])
    binary = glb[end+8:]
    slot = i-6
    run = c.CDLL("./libreader.so").multi_plan
    run.argtypes = [c.c_void_p,c.c_size_t,c.c_uint]+[c.c_void_p,c.c_size_t]*3
    span = np.zeros(2,np.uint32)
    assert run(glb,len(glb),slot,vertices.ctypes.data,24,span.ctypes.data,2,ops.ctypes.data,11)==1024
    material = doc["materials"][0]
    info = material["emissiveTexture"] if slot else material["pbrMetallicRoughness"]["baseColorTexture"]
    image = doc["images"][doc["textures"][info["index"]]["source"]]
    view = doc["bufferViews"][image["bufferView"]]
    assert list(span)==[view["byteOffset"],view["byteLength"]]
    rgba = np.array(Image.open(BytesIO(binary[span[0]:sum(span)])).convert("RGBA"))
    assert rgba.shape==(1024,1024,4)
    (web/f"{i}.rgba").write_bytes(rgba.tobytes())
    prim = doc["meshes"][0]["primitives"][0]

    def values(k,n,dtype="<f4"):
        a = doc["accessors"][k]
        start = doc["bufferViews"][a["bufferView"]]["byteOffset"]+a.get("byteOffset",0)
        return np.frombuffer(binary,dtype,a["count"]*n,offset=start).reshape(-1,n)

    indices = values(prim["indices"],1,"u1").ravel()[:6]
    pos = values(prim["attributes"]["POSITION"],3)[indices][:,[0,2]]
    key = "TEXCOORD_"+str(info.get("texCoord",0))
    uv = values(prim["attributes"][key],2)[indices]
    np.testing.assert_allclose(vertices,np.column_stack((pos*.5,uv)),atol=2e-6,rtol=0)
    axis = (np.arange(128)+.5)/64-1
    grid = np.stack(np.meshgrid(axis,-axis),axis=-1)
    plane = np.concatenate([grid,np.ones((128,128,1))],axis=2)
    coords = np.zeros((128,128,2))
    for tri in [slice(0,3),slice(3,6)]:
        basis = np.column_stack((pos[tri],np.ones(3)))
        weights = plane@np.linalg.inv(basis)
        mask = np.min(weights,axis=-1)>=-1e-6
        coords[mask] = weights[mask]@uv[tri]
    x,y = np.moveaxis(coords*1024-.5,-1,0)
    assert x.min()>=0 and y.min()>=0
    return rgba,sample(rgba,x,y)


def invalid_cases():
    image = (web/"UV.png").read_bytes()
    for edit in [dict(offset=[1]),dict(scale=[1,2,3]),dict(rotation="bad"),dict(texCoord=1)]:
        doc = json.loads(source)
        info = doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]
        info["extensions"]["KHR_texture_transform"] = edit
        assert not load(0,image,json.dumps(doc).encode()),edit
    doc = json.loads(source)
    info = doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]
    info["texCoord"] = 1
    info["extensions"]["KHR_texture_transform"]["texCoord"] = 0
    assert load(0,image,json.dumps(doc).encode())==256
    doc["extensionsRequired"] = ["KHR_texture_transform"]
    assert not load(0,image,json.dumps(doc).encode())
    assert not load(0,image,source.replace(b"UV.png",b"Arrow.png"))


invalid_cases()
host.begin_colors(0)
try:
    for i in range(8):
        if i<6:
            file = web/("UV.png" if i<3 else "Arrow.png")
            rgba = np.array(Image.open(file).convert("RGBA"))
            assert load(i,file.read_bytes())==len(rgba)
            expected = reference(i,rgba)
            file.with_suffix(".rgba").write_bytes(rgba.tobytes())
        else:
            rgba,expected = multi(i)
        payload = vertices.tobytes()+rgba.tobytes()
        pixels = np.empty_like(expected)
        host.draw_quad(ops.ctypes.data,payload,len(payload),shader,pixels.ctypes.data)
        error = abs(pixels.astype(int)-expected).max()
        print("Quad",i,"native max byte error",error)
        assert error<=2
        (web/f"{i}.vertices").write_bytes(vertices.tobytes())
        (web/f"{i}.pixels").write_bytes(pixels.tobytes())
        (web/f"{i}.expected").write_bytes(expected.tobytes())
finally:
    host.end_colors()

(web/"index.html").write_text('<canvas width="392" height="260"></canvas><link rel="icon" href="data:,"><script type="module" src="quad.js"></script>')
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
