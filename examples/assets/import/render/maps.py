"""Add synthetic test maps to a local copy of the pinned CC0 Knight."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from struct import pack
from subprocess import run
import numpy as np
from PIL import Image

SLOTS=("normal","orm","emissive")


def fixture():
    data=Path("Knight.glb").read_bytes()
    end=20+int.from_bytes(data[12:16],"little")
    doc=json.loads(data[20:end])
    buf=bytearray(data[end+8:])
    y,x=np.mgrid[:128,:128]*(2*np.pi/128)
    nx,ny=.31*np.sin(x*9),.27*np.cos(y*7)
    stripe=np.cos(x*6+y*3)>.84
    maps=[[(nx+1)/2,(ny+1)/2,(np.sqrt(1-nx**2-ny**2)+1)/2],
          [.55+.4*np.cos(x*5),.68+.25*np.sin(y*4),.15+.75*stripe],
          [stripe*.12,stripe*.71,stripe*.96]]
    doc["samplers"][0].update(minFilter=9729,magFilter=9729)
    assert len(doc["textures"])==1
    for channels in maps:
        image=BytesIO()
        Image.fromarray(np.rint(np.stack(channels,axis=-1)*255).astype("uint8")).save(image,"PNG")
        buf.extend(bytes(-len(buf)%4))
        doc["textures"].append(dict(sampler=0,source=len(doc["images"])))
        doc["images"].append(dict(bufferView=len(doc["bufferViews"]),mimeType="image/png"))
        doc["bufferViews"].append(dict(buffer=0,byteOffset=len(buf),byteLength=image.tell()))
        buf.extend(image.getvalue())
    buf.extend(bytes(-len(buf)%4))
    doc["buffers"][0]["byteLength"]=len(buf)
    m=doc["materials"][0]
    m.update(normalTexture=dict(index=1,scale=.8),occlusionTexture=dict(index=2,strength=.7),
             emissiveTexture=dict(index=3),emissiveFactor=[.1,.4,.75])
    m["pbrMetallicRoughness"].update(metallicRoughnessTexture=dict(index=2),
                                     metallicFactor=.8,roughnessFactor=.85)

    def encode(d):
        body=json.dumps(d,separators=(",",":")).encode()
        body+=b" "*(-len(body)%4)
        return (pack("<4sIII4s",b"glTF",2,28+len(body)+len(buf),len(body),b"JSON")
                +body+pack("<I4s",len(buf),b"BIN\0")+buf)

    Path("request.json").write_text(json.dumps(dict(node=52,part=0,clip=48,channels=True)))
    for key,patch in [("sampler",{"minFilter":9987}),("normalTexture",{"texCoord":1}),
                      ("occlusionTexture",{"index":1}),("emissiveTexture",{"index":99})]:
        bad=deepcopy(doc)
        obj=bad["samplers"][0] if key=="sampler" else bad["materials"][0][key]
        obj.update(patch)
        Path("source.glb").write_bytes(encode(bad))
        rejected=run(["./cook"],capture_output=True)
        assert rejected.returncode!=0 and b"Import rejected" in rejected.stdout,rejected
    Path("MappedKnight.glb").write_bytes(encode(doc))


def deliver(lib,material,first,folder,cook,inputs,textures,images):
    if not material["maps"]:
        return {}
    assert material["schema"] in (2,3)
    expected={"normal":1,"orm":1} if folder.name=="alien" else {"normal":.8,"orm":.7,"emissive":1}
    assert len(material["maps"])==len(expected)
    for m in material["maps"]:
        assert np.isclose(m["amount"],expected[m["slot"]])
    result={}
    for m in material["maps"]:
        slot=m["slot"]
        if textures:
            image=images[m["image_sha256"]]
            stem=folder/textures[slot]
            artifact,meta=stem.with_suffix(".bmas").read_bytes(),stem.with_suffix(".json").read_bytes()
        else:
            image=Path(slot+".image").read_bytes()
            assert sha256(image).hexdigest()==m["image_sha256"]
            artifact,meta=cook(image)
            (folder/(slot+".bmas")).write_bytes(artifact)
            (folder/(slot+".json")).write_bytes(meta)
        original=Image.open(BytesIO(image)).convert("RGBA")
        rgba=np.zeros((original.height,original.width,4),np.uint8)
        def publish(index,payload):
            return lib.publish_map(index,*inputs(*first,meta,payload),rgba.ctypes.data,rgba.size)
        index=SLOTS.index(slot)+1
        assert publish(index,artifact)==1
        for edit in [{"schema":1},{"has_uv0":False},{"maps":[m,m]},
                     {"maps":[m|{"amount":-1}]},{"maps":[m|{"slot":"other"}]}]:
            altered=json.dumps(json.loads(first[1])|edit).encode()
            assert lib.publish_map(index,*inputs(first[0],altered,meta,artifact),rgba.ctypes.data,rgba.size)==0
        assert publish(index%3+1,artifact)==0
        for bad in [b"",artifact[:-1],artifact[:-1]+bytes([artifact[-1]^1])]:
            assert publish(index,bad)==0
            assert rgba.tobytes()==original.tobytes()
        result[slot]=rgba
    return result
