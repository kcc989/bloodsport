"""Test glTF alpha, depth and sun shadows against independent coverage."""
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
binary = Path("CompareAlphaCoverage.bin").read_bytes()
plan = c.CDLL("./libreader.so").mask_plan
plan.argtypes = [c.c_void_p,c.c_size_t]*3
draw = c.CDLL("./mask.so").draw_mask
draw.argtypes = [c.c_void_p]*4+[c.c_uint]+[c.c_void_p]*3
spot = c.CDLL("./libreader.so").mask_spot
spot.argtypes = [c.c_void_p,c.c_size_t,c.c_uint,c.c_void_p,c.c_size_t]
draw.restype = None
packet = np.zeros(608,np.uint8)
bind = np.zeros((8,12),np.uint32)
frames = np.zeros(16*8,np.float32)
cx,cy = -1+1/2048,-1/2048
for i,(u,v) in enumerate([(0,1),(1,1),(1,0),(0,0)]*2):
    x,y = u*2-1,1-v*2
    bind[i,:3].view("<f4")[:] = [cx+.75*x,cy+.75*y,1] if i<4 else [4*x,2*y,0]
    bind[i,7] = 0x3f800000
    bind[i,11] = 0x80000000 | u*32767 | v*32767<<15
    frames[i*7:i*7+7] = [0,0,1,1,0,0,1]
(web/"bind").write_bytes(bind.tobytes())
(web/"frames").write_bytes(frames.tobytes())
base = np.array(Image.open("FurBaseColorAlpha.png").convert("RGBA"))
assert base.shape==(1024,1024,4)
# Explicit level selection, with a box average of linear alpha.
small = np.rint(base.reshape(128,8,128,8,4).mean((1,3))).astype(np.uint8)
for tex in (base,small):
    (web/f"{len(tex)}.rgba").write_bytes(tex.tobytes())


def cook(scene):
    src = json.dumps(scene).encode()
    return plan(src,len(src),binary,len(binary),packet.ctypes.data,1)


def reference(image,tex,gain,cutoff,step=None):
    def passes(x,y):
        u,v = (x-cx)/1.5+.5,(cy-y)/1.5+.5
        inside = (u>=0)&(u<1)&(v>=0)&(v<1)
        def index(a):
            return np.clip(np.floor(a*len(tex)).astype(int),0,len(tex)-1)
        alpha = tex[index(v),index(u),3].astype(np.float32)/np.float32(255)
        return inside & (alpha*np.float32(gain)>=np.float32(cutoff))

    y,x = np.mgrid[:256,:512]+.5
    front = passes((x-256)/128,(128-y)/128)
    actual = image[:,:,0]>100
    assert np.array_equal(front,actual),np.count_nonzero(front!=actual)
    assert np.all(image[:,:210,2][~front[:,:210]]>120)  # depth holes expose the blue wall
    # Receiver plane z=0, sun direction (-12,0,5). Invert each texel
    # center of its orthographic 1024-wide shadow map onto the z=1 card.
    wx,wy = (x-256)/64,(128-y)/64
    # A 5-12-13 light direction and radius 3.75 advance 13 and 5
    # source texels per shadow texel. The small focus offset keeps
    # nearest samples and projected receiver centers away from ties.
    sx = np.floor((1+(wx-1/4096)/(3.75*2.6))*512)
    sy = np.floor((1-(wy-1/4096)/3.75)*512)
    blocked = np.zeros_like(x)
    for j in range(-1,2):
        for i in range(-1,2):
            px = ((sx+i+.5)/512-1)*3.75*2.6-2.4+1/4096
            py = 1/4096+(1-(sy+j+.5)/512)*3.75
            blocked += passes(px,py)
    # Quantized diffuse on a blue receiver, including the lit pass haze.
    light = .04+6*(1-blocked/9)/(3*np.pi)
    t = np.clip((abs(wx)-2)/4.3,0,1)
    blue = light/(1+light)
    blue += (.019607-blue)*t*t*(3-2*t)
    expected = np.rint(255*(1.055*blue**(1/2.4)-.055))
    err = abs(image[:,:,2]-expected)[~front]
    print("passing / shadowed / receiver RGB-B error mean,max",front.sum(),(blocked>0).sum(),err.mean(),err.max())
    assert err.mean()<.1 and err.max()<=2
    if step is None:
        return

    # Perspective cone aimed along -Z. The half-angle tangent is four.
    # Project each wall center to the spot tile and intersect each PCF
    # tap with the card at z=1, independently of the directional test.
    lx,ly = -4-.46875*step+5/4096,(step-1)*.75+1/4096
    sx = np.floor((1+(wx-lx)/10)*512)
    sy = np.floor((1-(wy-ly)/10)*512)
    shade = np.zeros_like(wx)
    for j in range(-1,2):
        for i in range(-1,2):
            px = lx+((sx+i+.5)/512-1)*6
            py = ly+(1-(sy+j+.5)/512)*6
            shade += passes(px,py)
    d2 = (wx-lx)**2+(wy-ly)**2+2.5**2
    cosine = 2.5/np.sqrt(d2)
    outer = 1/np.sqrt(17)
    a = np.clip((cosine-outer)/(.7-outer),0,1)
    flux = 128*a*a*(3-2*a)/(.01+d2)
    green = .04+np.rint(3*cosine)/(3*np.pi)*flux*(1-shade/9)
    green = green/(1+green)
    green += (.007851-green)*t*t*(3-2*t)
    expected = np.rint(255*(1.055*green**(1/2.4)-.055))
    err = abs(image[:,:,1]-expected)[~front]
    covered = ((shade>0)&~front).sum()
    print("spot step / visible shadow pixels / green mean,max",step,covered,err.mean(),err.max())
    assert covered>5000 and err.mean()<.1 and err.max()<=2


images = []
spots = []
for i in range(6):
    scene = deepcopy(doc)
    m = scene["materials"][2]
    if i==1:
        m["alphaMode"]="OPAQUE"
    if i==2:
        del m["alphaCutoff"]
    if i==3:
        m["pbrMetallicRoughness"]["baseColorFactor"]=[1,1,1,.35]
    if i==4:
        m["alphaCutoff"]=1.1
    tex = small if i==5 else base
    assert cook(scene)==608
    cutoff = m.get("alphaCutoff",.5) if m["alphaMode"]=="MASK" else 0
    gain = m["pbrMetallicRoughness"].get("baseColorFactor",[1]*4)[3]
    assert packet.view("<f4")[144]==np.float32(cutoff)
    assert packet.view("<f4")[136]==np.float32(gain)
    (web/f"{i}.json").write_text(json.dumps(scene))
    (web/f"{i}.frame").write_bytes(packet.tobytes())
    image = np.empty((256,512,4),np.uint8)
    moving = i in (0,5)
    packets = np.zeros((3,1440),np.uint8)
    sequence = np.empty((3,256,512,4),np.uint8)
    if moving:
        for step,row in enumerate(packets):
            assert spot(packet.ctypes.data,1,step,row.ctypes.data,1)==1440
        (web/f"{i}.spots").write_bytes(packets.tobytes())
    draw(bind.ctypes.data,frames.ctypes.data,packet.ctypes.data,tex.ctypes.data,len(tex),image.ctypes.data,
         packets.ctypes.data if moving else None,sequence.ctypes.data if moving else None)
    if moving:
        for step,frame in enumerate(sequence):
            reference(frame,tex,gain,cutoff,step)
            assert np.array_equal(frame[:,:,2],image[:,:,2])
            spots.append(frame)
    reference(image,tex,gain,cutoff)
    images.append(image)
for change in [dict(alphaMode="BLEND"),dict(alphaCutoff=-.01),dict(alphaCutoff="x")]:
    scene=deepcopy(doc)
    scene["materials"][2].update(change)
    assert not cook(scene)

(web/"index.html").write_text('<canvas width="1024" height="1536"></canvas><link rel="icon" href="data:,"><script type="module" src="mask.js"></script>')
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
capture = np.array(Image.open(sys.argv[1]).convert("RGB"))
images.extend(spots)
native = np.vstack([np.hstack(images[i:i+2]) for i in range(0,len(images),2)])
delta = abs(capture.astype(int)-native[:,:,:3])
print("Chromium vs native mean/max byte error",delta.mean(),delta.max())
assert delta.max()<=2
