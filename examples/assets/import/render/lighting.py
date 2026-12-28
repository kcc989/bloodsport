"""Use installed Blood material packing and the public native lit pass."""
import ctypes as c
import numpy as np
from PIL import Image


def compatible(material,sampler,allow_base=False):
    if material.get("alphaMode","OPAQUE")!="OPAQUE":
        raise ValueError("Only OPAQUE is supported by this lit profile")
    if "baseColorTexture" not in material.get("pbrMetallicRoughness",{}):
        return
    if any(sampler.get(key,10497)!=10497 for key in ("wrapS","wrapT")):
        raise ValueError("Only repeat addressing is supported")
    if sampler.get("magFilter",9729)!=9729:
        raise ValueError("Only linear magnification is supported")
    mode=sampler.get("minFilter",9729)
    if mode==9729 or (allow_base and mode==9987):
        return
    raise ValueError("Expected linear minification, no implicit mip fallback")


def validate_fixture(doc,nodes):
    for node in nodes:
        p=doc["meshes"][doc["nodes"][node]["mesh"]]["primitives"][0]
        m=doc["materials"][p["material"]]
        base=m.get("pbrMetallicRoughness",{}).get("baseColorTexture")
        if not base:
            compatible(m,{})
            continue
        texture=doc["textures"][base["index"]]
        sampler=doc["samplers"][texture["sampler"]] if "sampler" in texture else {}
        compatible(m,sampler,True)
        if sampler.get("minFilter")==9987:
            print("Explicit linear level-zero override for glTF sampler 9987, node",node)
        # Exercise strict mode and unsupported overrides without mutating the source.
        for change,override in [({"minFilter":9987},False),({"magFilter":9728},True),
                                ({"minFilter":9984},True),({"wrapT":33071},True)]:
            try:
                compatible(m,sampler|change,override)
            except ValueError:
                continue
            raise AssertionError(change)
        for mode in ("MASK","BLEND"):
            try:
                compatible(m|{"alphaMode":mode},sampler,True)
            except ValueError:
                continue
            raise AssertionError(mode)


def capture_lit(lib,job,frames,indices,rgba,first,material):
    count=indices.size*(2 if material["double_sided"] else 1)
    camera=np.array(job["camera"],np.float32)
    bind=np.empty(12*count,np.uint32)
    offsets=np.empty(16*count,np.float32)
    packet=np.zeros(544,np.uint8)
    draw=c.CDLL("./paint.so").draw_base
    draw.argtypes=[c.c_void_p]*4+[c.c_uint,c.c_uint,c.c_void_p]
    draw.restype=None
    lib.lit_skin.argtypes=[c.c_void_p,c.c_size_t]*8
    result=[]
    for v in frames:
        assert lib.lit_skin(first[0],len(first[0]),first[1],len(first[1]),v.ctypes.data,v.size,
            indices.ctypes.data,indices.size,camera.ctypes.data,1,bind.ctypes.data,bind.size,
            offsets.ctypes.data,offsets.size,packet.ctypes.data,1)==208
        row=packet[160:208].view(np.float32)
        assert np.allclose(row[:5],material["base"][:3]+[material["metallic"],material["roughness"]])
        assert np.allclose(row[8:11],material["emissive"]) and row[11]==count
        image=np.empty((384,384,4),np.uint8)
        draw(bind.ctypes.data,offsets.ctypes.data,packet.ctypes.data,rgba.ctypes.data,
             job["width"],job["height"],image.ctypes.data)
        result.append(Image.fromarray(image).convert("RGB"))
    return result
