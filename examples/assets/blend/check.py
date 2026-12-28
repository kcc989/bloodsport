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

from filtering import cook_tiles, sample

lod = int(sys.argv[-1]) if "--lod" in sys.argv else 0
mapped = "--mapped" in sys.argv or lod>0
lit = (lod or 2) if mapped else int("--lit" in sys.argv)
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
original = deepcopy(doc)
atlas = tex
if mapped:
    orm = np.array(Image.open("FurORM.jpg").convert("RGBA"))
    normal = np.array(Image.open("FurNormal.png").convert("RGBA"))
    glow = np.array(Image.open("FurEmissive.jpg").convert("RGBA"))
    atlas = np.zeros((2048,2048,4),np.uint8)
    atlas[:1024,:1024] = tex
    atlas[:1024,1024:] = orm
    atlas[1024:,:1024] = normal
    atlas[1024:1536,1024:1536] = glow
    if lod:
        atlas,tiles = cook_tiles(atlas)
    # Preserve the authored channels and vary factors on the duplicate.
    duplicate = doc["materials"][4]
    duplicate["pbrMetallicRoughness"].update(metallicFactor=.9,roughnessFactor=.9)
    duplicate["normalTexture"]["scale"] = .45
    duplicate["occlusionTexture"]["strength"] = .35
    duplicate["emissiveFactor"] = [.015,.05,.18]
elif lit:
    # Author factor-only variants, retaining the original base map and alpha modes.
    for i,metal,rough in [(0,0,.65),(2,.2,.7),(3,.5,.55),(4,.85,.8)]:
        m = doc["materials"][i]
        for name in ["normalTexture","occlusionTexture","emissiveTexture"]:
            m.pop(name,None)
        pbr = m["pbrMetallicRoughness"]
        pbr.pop("metallicRoughnessTexture",None)
        pbr.update(metallicFactor=metal,roughnessFactor=rough)
        if i==4:
            m["emissiveFactor"] = [.01,.03,.12]
json_data = json.dumps(doc).encode()
(web/"cards.json").write_bytes(json_data)
(web/"cards.rgba").write_bytes(atlas.tobytes())
plan = c.CDLL("./libreader.so").blend_plan
plan.argtypes = [c.c_void_p,c.c_size_t]*3+[c.c_uint]*2+[c.c_void_p,c.c_size_t]*2
host = c.CDLL("./sample.so")
host.draw_blend.argtypes = [c.c_void_p,c.c_void_p,c.c_uint,c.c_char_p,c.c_char_p,c.c_void_p]
host.draw_blend.restype = host.end_colors.restype = None
ops = np.zeros((26,8),np.uint32)
data = np.zeros(320+atlas.size,np.uint8)
data[320:] = atlas.ravel()
common = (web/"card.wgsl").read_bytes()
shaders = [common+(web/(s+".wgsl")).read_bytes() for s in ("solid","over")]


def prepare(order,premul,source=json_data):
    ids = np.array(order,np.uint32)
    return plan(source,len(source),bin_data,len(bin_data),ids.ctypes.data,len(ids),premul,lit,
                data.ctypes.data,80,ops.ctypes.data,26)


def shade(rgb,material,u,v):
    pbr = material["pbrMetallicRoughness"]
    metal = pbr.get("metallicFactor",1.)
    rough = pbr.get("roughnessFactor",1.)
    emission = np.array(material.get("emissiveFactor",[0,0,0]))
    ao,nl,nv,nh2 = 1.,.8,1.,.9
    if mapped:
        # Sample original images independently of the GPU atlas layout.
        x,y = (u*1024).astype(int),(v*1024).astype(int)
        if lod:
            packed = sample(tiles[1][lod],u,v,False)[:,:3]
            g = sample(tiles[3][lod-1],u,v,True)[:,:3]
            n = sample(tiles[2][lod],u,v,False)[:,:3]*2-1
        else:
            packed = orm[y,x,:3]/255
            g = glow[(v*512).astype(int),(u*512).astype(int),:3]/255
            g = np.where(g<=.04045,g/12.92,((g+.055)/1.055)**2.4)
            n = normal[y,x,:3]/127.5-1
        metal *= packed[:,2:3]
        rough *= packed[:,1:2]
        ao = 1+(packed[:,0:1]-1)*material["occlusionTexture"].get("strength",1)
        emission = emission*g
        n[:,:2] *= np.array([1,-1])*material["normalTexture"].get("scale",1)
        n /= np.linalg.norm(n,axis=1,keepdims=True)
        nl = np.maximum(0,n@np.array([[.48],[.36],[.8]]))
        nv = n[:,2:3]
        nh2 = ((nl+nv)**2)/3.6
    a2 = np.maximum(.0025,rough**2)**2
    d = a2/(np.pi*(1+nh2*(a2-1))**2)
    def smith(c):
        return 2*c/(c+np.sqrt(c*c+(1-c*c)*a2))
    f0 = .04*(1-metal)+rgb*metal
    fresnel = f0+(1-f0)*(1-np.sqrt(.9))**5
    specular = fresnel*d*smith(nl)*smith(nv)/(4*nv)
    diffuse = nl*(1-fresnel)*(1-metal)*rgb/np.pi
    result = (specular+diffuse)*[2,1.7,1.4]+rgb*[.12,.15,.2]*ao+emission
    assert result.min()>=0 and result.max()<=1, result.max()
    return result


def reference(order):
    color = np.zeros((256,256,4))
    depth = np.ones((256,256))
    y,x = np.mgrid[:256,:256]+.5
    for index in [0,1,*order]:
        left,top,width,height,z = [(0,0,192,256,.9),(80,32,96,192,.2),
                                   (16,16,192,192,.7),(48,48,192,192,.4)][index]
        material = doc["materials"][[0,2,3,4][index]]
        factor = material["pbrMetallicRoughness"]["baseColorFactor"]
        if lod==4:
            left,top,width,height = left/2+64,top/2+64,width/2,height/2
        shift = .4375 if lod else .0625
        u,v = (x-left-shift)/width,(y-top-shift)/height
        hit = (u>=0)&(v>=0)&(u<1)&(v<1)&(z<depth)
        if lod:
            pixel = sample(tiles[0][lod],u[hit],v[hit],True)
        else:
            pixel = tex[(v[hit]*1024).astype(int),(u[hit]*1024).astype(int)]/255
            rgb = pixel[:,:3]
            pixel[:,:3] = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
        pixel *= factor
        if lit:
            pixel[:,:3] = shade(pixel[:,:3],material,u[hit],v[hit])
        mode = material.get("alphaMode","OPAQUE")
        if lod and mode=="MASK":
            margin = abs(pixel[:,3]-material["alphaCutoff"]).min()
            print("minimum cutoff margin",margin)
            assert margin>1e-7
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
if mapped:
    for key,patch in [("normalTexture",{"texCoord":1}),
                      ("occlusionTexture",{"index":1}),
                      ("emissiveTexture",{"extensions":{"KHR_texture_transform":{"offset":[.1,0]}}})]:
        bad = deepcopy(doc)
        bad["materials"][3][key].update(patch)
        assert not prepare([2,3],0,json.dumps(bad).encode())
elif lit:
    for key in ["normalTexture","occlusionTexture","emissiveTexture","metallicRoughnessTexture"]:
        bad = deepcopy(doc)
        src,dst = original["materials"][3],bad["materials"][3]
        if key=="metallicRoughnessTexture":
            src,dst = src["pbrMetallicRoughness"],dst["pbrMetallicRoughness"]
        dst[key] = src[key]
        assert not prepare([2,3],0,json.dumps(bad).encode())
print("lit",lit)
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
    # The runner exercises unlit first. Lighting must never change coverage.
    alpha = Path(f"{i}.alpha")
    if lod:
        assert error[:,:,3].max()<=1
    elif lit:
        assert image[:,:,3].tobytes()==alpha.read_bytes()
    else:
        alpha.write_bytes(image[:,:,3].tobytes())
    frames.append(image)
host.end_colors()
change = np.any(frames[0][:,:,:3]!=frames[1][:,:,:3],axis=2)
print("order-sensitive pixels",change.sum())
assert change.sum()>(1000 if lod==4 else 5000)
assert np.count_nonzero((frames[0][:,:,3]>0)&(frames[0][:,:,3]<255))>(250 if lod==4 else 1000)
for a,b in zip(frames[:2],frames[2:]):
    assert abs(a.astype(int)-b).max()<=2

(web/"index.html").write_text(f'<link rel="icon" href="data:,"><body data-lit="{int(lit)}"><canvas width="512" height="512"></canvas><script type="module" src="blend.js"></script>')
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
