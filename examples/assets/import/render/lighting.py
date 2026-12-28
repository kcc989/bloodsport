"""Use installed Blood material packing and the public native lit pass."""
import ctypes as c
import json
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


class LitMap(c.Structure):
    _fields_=[("rgba",c.c_void_p),("width",c.c_uint),("height",c.c_uint),("bytes",c.c_size_t)]


def capture_lit(lib,job,frames,indices,rgba,first,material,maps,groups):
    textures=(LitMap*3)()
    for i,name in enumerate(("normal","orm","emissive")):
        if name in maps:
            src=maps[name]
            textures[i]=LitMap(src.ctypes.data,src.shape[1],src.shape[0],src.size)
    records=groups or [(*first,indices.size)]
    manifests=b"".join(m for m,_,_ in records)
    surfaces=b"".join(s for _,s,_ in records)
    layout=np.array([(len(m),len(s),n) for m,s,n in records],np.uint32)
    lengths=[n*(2 if json.loads(s)["double_sided"] else 1) for _,s,n in records]
    count=sum(lengths)
    size=160+48*len(records)
    camera=np.array(job["camera"],np.float32)
    bind=np.empty(12*count,np.uint32)
    offsets=np.empty(16*count,np.float32)
    packet=np.zeros(544,np.uint8)
    draw=c.CDLL("./paint.so").draw_base
    draw.argtypes=[c.c_void_p]*4+[c.c_uint,c.c_uint,c.c_void_p,c.c_void_p]
    draw.restype=None
    lib.lit_skin.argtypes=[c.c_void_p,c.c_size_t]*9
    result=[]
    for v in frames:
        def prepare(table):
            return lib.lit_skin(manifests,len(manifests),surfaces,len(surfaces),table.ctypes.data,table.size,
                v.ctypes.data,v.size,indices.ctypes.data,indices.size,camera.ctypes.data,1,
                bind.ctypes.data,bind.size,offsets.ctypes.data,offsets.size,packet.ctypes.data,1)
        if groups:
            split=layout.copy()
            split[0,2]-=1
            split[1,2]+=1
            for bad in (layout[:-1],split,np.tile(layout,(9,1))):
                assert prepare(bad)==0
        assert prepare(layout)==size
        assert packet[156:160].view(np.uint32)[0]==len(records)
        for i,(_,surface,_) in enumerate(records):
            info=json.loads(surface)
            row=packet[160+48*i:208+48*i].view(np.float32)
            assert np.allclose(row[:5],info["base"][:3]+[info["metallic"],info["roughness"]])
            assert np.allclose(row[8:11],info["emissive"]) and row[11]==sum(lengths[:i+1])
        if groups:
            # Reconstruct the expected corner stream independently, including
            # each range's own reversed faces before advancing to the next.
            expected=[]
            offset=0
            for _,surface,n in records:
                front=indices[offset:offset+n]
                expected.append(front)
                if json.loads(surface)["double_sided"]:
                    expected.append(front.reshape(-1,3)[:,[0,2,1]].ravel())
                offset+=n
            xyz=bind.reshape(-1,12)[:,:3].view(np.float32)
            assert np.array_equal(xyz,v[np.concatenate(expected),:3])
        if maps:
            amounts={m["slot"]:m["amount"] for m in material["maps"]}
            style=int(amounts["orm"]*255+.5)*256+(0 if "emissive" in maps else 64)
            assert np.isclose(row[5],amounts["normal"]) and int(row[7])==style
        image=np.empty((384,384,4),np.uint8)
        draw(bind.ctypes.data,offsets.ctypes.data,packet.ctypes.data,rgba.ctypes.data,
             job["width"],job["height"],textures,image.ctypes.data)
        if groups and not result:
            for i in range(len(groups)):
                control=np.empty_like(image)
                alternate=packet.copy()
                alternate[160+i*48:172+i*48].view(np.float32)[:]=[1.,0.,0.]
                draw(bind.ctypes.data,offsets.ctypes.data,alternate.ctypes.data,rgba.ctypes.data,
                     job["width"],job["height"],textures,control.ctypes.data)
                delta=np.max(np.abs(image.astype(int)-control),axis=2)
                print("range",i,"indices",lengths[i],"pixels",np.count_nonzero(delta>2))
                assert np.count_nonzero(delta>2)>0
        if maps and not result:
            control=np.empty_like(image)
            for i,(name,color) in enumerate([("normal",[128,128,255]),("orm",[255,255,255]),("emissive",[0,0,0])]):
                if name not in maps:
                    continue
                saved=LitMap.from_buffer_copy(textures[i])
                neutral=np.array(color+[255],np.uint8)
                textures[i]=LitMap(neutral.ctypes.data,1,1,4)
                draw(bind.ctypes.data,offsets.ctypes.data,packet.ctypes.data,rgba.ctypes.data,
                     job["width"],job["height"],textures,control.ctypes.data)
                textures[i]=saved
                delta=np.max(np.abs(image.astype(int)-control),axis=2)
                print("neutral",name,np.count_nonzero(delta>2))
                assert np.count_nonzero(delta>2)>10
        result.append(Image.fromarray(image).convert("RGB"))
    return result
