"""Reference the public lit renderer with a fixed camera and no shadows."""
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
from reference import verify
from playwright.sync_api import sync_playwright

web = Path("web")
doc = json.loads(Path("NormalTangentTest.gltf").read_bytes())
binary = Path("NormalTangentTest0.bin").read_bytes()
plan = c.CDLL("./libreader.so").paint_plan
plan.argtypes = [c.c_void_p,c.c_size_t]*2+[c.c_uint]*2+[c.c_void_p,c.c_size_t]*5
inspect = c.CDLL("./libreader.so").inspect_emission
inspect.argtypes = [c.c_void_p,c.c_size_t]*2
sample = (web/"CompareEmissiveStrength.glb").read_bytes()
values = np.empty(4,np.float32)
assert inspect(sample,len(sample),values.ctypes.data,4)==1
assert np.array_equal(values,[1,1,1,3])
print("Khronos raw and scaled emission",values)
draw = c.CDLL("./paint.so").draw_paint
draw.argtypes = [c.c_void_p]*3+[c.c_uint]+[c.c_void_p]*4
draw.restype = None
bind = np.zeros((46644,12),np.uint32)
frames = np.zeros(46644*16,np.float32)
packet = np.zeros(544,np.uint8)
maps = []
for slot in ("BaseColor","Normal","OcclusionRoughnessMetallic"):
    rgba = np.array(Image.open(f"NormalTangentTest_{slot}.png").convert("RGBA"))
    assert rgba.shape==(2048,2048,4)
    (web/f"{slot}.rgba").write_bytes(rgba.tobytes())
    maps.append(rgba)


def split():
    # Two primitives share vertex accessors. Reorder triangle indices by side.
    scene = deepcopy(doc)
    positions = np.frombuffer(binary,"<f4",3983*3,47796).reshape(-1,3)
    tri = np.frombuffer(binary,"<u2",23322,127456).reshape(-1,3)
    left = positions[tri,0].mean(axis=1)<0
    data = binary[:127456]+tri[left].tobytes()+tri[~left].tobytes()
    end = int(left.sum()*3)
    assert 0<end<23322
    for i,indices in enumerate((tri[left],tri[~left])):
        a = dict(scene["accessors"][0],count=indices.size,byteOffset=0 if i==0 else end*2,
                 min=[int(indices.min())],max=[int(indices.max())])
        if i==0:
            scene["accessors"][0] = a
        else:
            scene["accessors"].append(a)
    parts = scene["meshes"][0]["primitives"]
    parts.append(dict(parts[0],indices=4,material=1))
    second = deepcopy(scene["materials"][0])
    scene["materials"].append(second)
    second["pbrMetallicRoughness"].update(baseColorFactor=[.5,.7,1,1],metallicFactor=.35,roughnessFactor=.72)
    second["occlusionTexture"]["strength"] = .5
    second.update(emissiveTexture={"index":0},emissiveFactor=[.3,.04,.1])
    second["normalTexture"].update(scale=.55,extensions={"KHR_texture_transform":{"scale":[2,2]}})
    scene["extensionsUsed"] = ["KHR_texture_transform"]
    return scene,data


def cook(scene,data,omit,bake=False):
    source = json.dumps(scene).encode()
    return plan(source,len(source),data,len(data),len(scene["meshes"][0]["primitives"]),omit,
                bind.ctypes.data,bind.size,frames.ctypes.data,frames.size,packet.ctypes.data,1,
                *([maps[2].ctypes.data,maps[2].size,packed.ctypes.data,packed.size] if bake else [0,0,0,0]))


def render(n,orm=None):
    img = np.empty((384,384,4),np.uint8)
    draw(bind.ctypes.data,frames.ctypes.data,packet.ctypes.data,n,*(m.ctypes.data for m in (maps if orm is None else [*maps[:2],orm])),img.ctypes.data)
    return img


packed = np.empty_like(maps[2])
def check(i,scene,data):
    bake = i in (4,5)
    n = cook(scene,data,0,bake)
    parts = scene["meshes"][0]["primitives"]
    assert n==160+48*len(parts),n
    count = 0
    for slot,part in enumerate(parts):
        number = scene["accessors"][part["indices"]]["count"]
        count += number*(2 if scene["materials"][part["material"]].get("doubleSided",False) else 1)
        assert packet.view(np.float32)[51+12*slot]==count
    assert packet.view(np.uint32)[24]==count
    if bake:
        # A positive lookup offset moves stored texels toward negative indices.
        red = maps[2][:,:,0]
        expected = np.roll(red,(256,-512),(0,1)) if i==4 else red[::-1,::-1]
        assert np.array_equal(packed[:,:,0],expected)
        assert np.array_equal(packed[:,:,1:],maps[2][:,:,1:])
        (web/f"{i}.rgba").write_bytes(packed.tobytes())
    (web/f"{i}.json").write_text(json.dumps(scene))
    (web/f"{i}.bin").write_bytes(data)
    (web/f"{i}.frame").write_bytes(packet[:n].tobytes())
    image = render(n,packed if bake else None)
    assert np.unique(image[:,:,0]).size>100
    print("material",i,n,"bytes",image.mean((0,1)))
    verify(scene,data,frames,maps,image)
    return image


original = check(0,doc,binary)
scene,data = split()
changed = check(1,scene,data)
assert np.count_nonzero(original!=changed)>10000

# Linear packed red affects ambient only, independently of MR modulation.
words = packet.view(np.float32)
assert int(words[47])>>8==255 and int(words[59])>>8==128
enabled = packet.copy()
def invert_red():
    maps[2][:,:,0] ^= 255
    result = render(256)
    maps[2][:,:,0] ^= 255
    return result

assert np.count_nonzero(invert_red()!=changed)>10000
words[[47,59]] += 32
assert np.count_nonzero(invert_red()!=render(256))>10000
packet[:] = enabled
words[36:39] = 0
assert np.array_equal(invert_red(),render(256))
assert cook(scene,data,1)==256
neutral = render(256)
assert np.array_equal(invert_red(),neutral)
assert np.all(changed<=neutral)
print("Native AO changed channels / peak",np.count_nonzero(neutral!=changed),(neutral-changed).max())
for absent in (False,True):
    disabled = deepcopy(scene)
    for m in disabled["materials"]:
        if absent:
            del m["occlusionTexture"]
        else:
            m["occlusionTexture"]["strength"] = 0
    assert cook(disabled,data,0)==256 and np.array_equal(render(256),neutral)

def gain(value):
    variant = deepcopy(scene)
    variant["extensionsUsed"].append("KHR_materials_emissive_strength")
    variant["materials"][1]["extensions"] = {"KHR_materials_emissive_strength":{"emissiveStrength":value}}
    return variant


dark = check(2,gain(0),data)
bright = check(3,gain(6),data)
# The second primitive includes a label triangle spanning the center. Its leftmost projected vertex is x=143.23.
assert np.array_equal(dark[:,:143],bright[:,:143])
assert np.all(dark<=changed) and np.all(changed<=bright)
assert np.count_nonzero(dark!=bright)>10000
for value in [-1,1e10,"bad"]:
    assert not cook(gain(value),data,1)
required = gain(2)
required["extensionsRequired"] = ["KHR_materials_emissive_strength"]
assert not cook(required,data,1)
constant = gain(4)
del constant["materials"][1]["emissiveTexture"]
assert cook(constant,data,1)==256
assert np.allclose(packet.view("<f4")[60:63],[1.2,.16,.4])
for change in [dict(emissiveFactor=[-1,0,0]),dict(occlusionTexture=dict(index=1,strength=2))]:
    bad = deepcopy(scene)
    bad["materials"][1].update(change)
    assert not cook(bad,data,1)
for edit in [dict(rotation=.2),dict(scale=[1,2]),dict(offset=[.25,0])]:
    bad = deepcopy(scene)
    bad["materials"][1]["normalTexture"]["extensions"]["KHR_texture_transform"] = edit
    assert not cook(bad,data,1)
for mode in ["MASK","BLEND","invalid"]:
    bad = deepcopy(scene)
    bad["materials"][0]["alphaMode"] = mode
    assert not cook(bad,data,1)
# Exercise KHR_texture_transform on AO alone, using the original mesh and ORM.
def transformed(**params):
    variant = deepcopy(doc)
    variant["extensionsUsed"] = ["KHR_texture_transform"]
    variant["materials"][0]["occlusionTexture"]["extensions"] = {"KHR_texture_transform":params}
    return variant

shift = transformed(offset=[.25,-.125])
assert not cook(shift,binary,0)
shifted = check(4,shift,binary)
flipped = check(5,transformed(scale=[-1,-1]),binary)
for image in (shifted,flipped):
    assert np.count_nonzero(image!=original)>10000
bad_wrap = deepcopy(shift)
bad_wrap["samplers"][0]["wrapS"] = 33071
different = transformed(texCoord=1)
attrs = different["meshes"][0]["primitives"][0]["attributes"]
attrs["TEXCOORD_1"] = attrs["TEXCOORD_0"]
packed.fill(77)
for bad in (bad_wrap,different,transformed(offset=[1/4096,0]),transformed(scale=[1,2]),
            transformed(rotation=.5),transformed(offset=[0,2])):
    assert not cook(bad,binary,0,True)
    assert np.all(packed==77)

# Turn the original source 180 degrees around Y, preserving UVs and winding.
def turn(scene,data):
    scene = deepcopy(scene)
    result = bytearray(data)
    for index,start in enumerate((0,47796),1):
        a = np.frombuffer(result,"<f4",3983*3,start).reshape(-1,3)
        a[:,[0,2]] *= -1
        scene["accessors"][index].update(min=a.min(0).tolist(),max=a.max(0).tolist())
    return scene,bytes(result)

rear = check(6,*turn(doc,binary))
mixed = deepcopy(scene)
mixed["materials"][1]["doubleSided"] = False
culled = check(7,*turn(mixed,data))
assert np.count_nonzero(rear!=culled)>10000

(web/"index.html").write_text('<canvas width="768" height="1536"></canvas><link rel="icon" href="data:,"><script type="module" src="paint.js"></script>')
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
delta = abs(capture.astype(int)-np.vstack((np.hstack((original,changed)),np.hstack((dark,bright)),np.hstack((shifted,flipped)),np.hstack((rear,culled))))[:,:,:3])
print("Chromium vs native mean/max byte error",delta.mean(),delta.max())
assert delta.max()<=2
