"""Pinned inputs plus synthetic atlases, native and browser upload parity."""
import ctypes as c
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
from card import check_card
from levels import selected_levels
from variants import variants
from pathlib import Path
from threading import Thread

import numpy as np
from playwright.sync_api import sync_playwright


def average(a):
    # Exact box integration for odd fixture sizes, vectorized 2x2 for large maps.
    h,w,_ = a.shape
    if h%2==0 and w%2==0:
        return a.reshape(h//2,2,w//2,2,-1).mean(axis=(1,3))
    for axis,extent in [(0,h),(1,w)]:
        cells = max(1,extent//2)
        edges = np.linspace(0,extent,cells+1)[:,None]
        columns = np.arange(extent)
        covered = np.minimum(edges[1:],columns+1)-np.maximum(edges[:-1],columns)
        weights = np.maximum(covered,0)*cells/extent
        a = np.moveaxis(np.tensordot(weights,a,axes=(1,axis)),0,axis)
    return a


def normalize(rgb,threshold):
    length = np.linalg.norm(rgb,axis=-1,keepdims=True)
    return np.where(length<=threshold,[0,0,1],rgb/np.maximum(length,1e-15))


def reduce_level(a,mode):
    values = a.astype(np.float64)/255
    rgb,alpha = values[:,:,:3],values[:,:,3:]
    opacity = average(alpha)
    if mode==2:
        unit = normalize(rgb*2-1,.007)
        color = (normalize(average(unit),1e-8)+1)/2
    else:
        if mode==1:
            rgb = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
        color = average(rgb*alpha)/np.maximum(opacity,1e-15)
        if mode==1:
            color = np.where(color<=.0031308,color*12.92,1.055*color**(1/2.4)-.055)
        color[opacity[:,:,0]<.5/255] = 0
    return np.floor(np.concatenate((color,opacity),axis=2)*255+.5).astype(np.uint8)


shader = Path("web/sampling.wgsl").read_bytes()
sample = c.CDLL("./sample.so").read_taps
sample.argtypes = [c.c_void_p,c.c_void_p,c.c_uint,c.c_char_p,c.c_void_p,c.c_uint]
sample.restype = None
cook = c.CDLL("./libreader.so").sample_tile
cook.argtypes = [c.c_void_p,c.c_size_t]*4
cases = []
def check(name,data,mode,rect=None,pad=0):
    h,w,_ = data.shape
    x,y,tw,th = rect or (0,0,w,h)
    desc = [w,h,x,y,tw,th,pad,mode]
    info = np.array(desc,dtype=np.uint32)
    reference = np.pad(data[y:y+th,x:x+tw],((pad,pad),(pad,pad),(0,0)),mode="edge")
    height,width,_ = reference.shape
    sizes = []
    while True:
        sizes.append((height,width,4))
        if height==width==1:
            break
        height,width = max(1,height//2),max(1,width//2)
    buf = np.empty(sum(int(np.prod(s)) for s in sizes),dtype=np.uint8)
    ops = np.zeros((7,8),dtype=np.uint32)
    count = cook(info.ctypes.data,8,data.ctypes.data,data.size,buf.ctypes.data,buf.size,ops.ctypes.data,7)
    assert count==len(sizes)
    offset = worst = 0
    for level,shape in enumerate(sizes):
        size = int(np.prod(shape))
        actual = buf[offset:offset+size].reshape(shape)
        delta = abs(actual.astype(np.int16)-reference).max()
        assert delta<=(1 if level else 0),(name,level,delta)
        worst = max(worst,int(delta))
        if level+1<count:
            if shape[0]>512:
                # Process even-height strips to bound the independent oracle's memory.
                reference = np.concatenate([reduce_level(block,mode) for block in np.split(actual,shape[0]//128)])
            else:
                reference = reduce_level(actual,mode)
        offset += size
    print(name,"levels",count,"worst channel difference",worst)
    Path("web",name+".bin").write_bytes(data.tobytes())
    native = np.empty(count*20,dtype=np.float32)
    sample(ops.ctypes.data,buf.ctypes.data,buf.size,shader,native.ctypes.data,count)
    assert np.isfinite(native).all()
    cases.append(dict(native=native.tolist(),name=name,info=desc,count=count,size=buf.size,digest=sha256(buf).hexdigest()))


def image(path,n):
    return np.frombuffer(Path(path,"texture.bmas").read_bytes(),dtype=np.uint8,offset=64).reshape(n,n,4)


check("normal",image("normal",2048),2)
check("color",image("box",256),1)
atlas = np.zeros((3,10,4),np.uint8)
atlas[:,:5] = [255,0,0,255]
atlas[:,5:] = [0,0,255,255]
atlas[1,2] = [0,255,0,0]
atlas[1,1] = [255,255,255,255]
check("linear",atlas,0,(0,0,5,3),1)
check("srgb",atlas,1,(0,0,5,3),1)
check("blue",atlas,1,(5,0,5,3),1)
atlas[:,:5] = [255,128,128,0]
atlas[1,2] = [128,255,128,255]
atlas[:,5:] = [0,127,127,255]
check("vectors",atlas,2,(0,0,5,3),1)
check("opposing",np.array([[[255,128,128,0],[0,127,127,255]]],np.uint8),2)
variants()
selected = selected_levels(sample,next(r["native"] for r in cases if r["name"]=="color"))
Path("web/cards.json").write_text(json.dumps(check_card(sample)))
Path("web/cases.json").write_text(json.dumps(cases))
Path("web/index.html").write_text('<input hidden type="file" multiple><link rel="icon" href="data:,"><script type="module" src="sampling.js"></script>')
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page = browser.new_page()
    page.on("console",lambda msg: print(msg.text))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.set_input_files("input",selected)
    page.wait_for_function("window.result!==undefined",timeout=90000)
    result = page.evaluate("window.result")
    assert result=="ok",result
    page.locator("canvas").screenshot(path=sys.argv[1])
    browser.close()
