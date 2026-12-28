"""Opt-in CC0 KayKit Adventurers 1.0 export. Only handles this exact GLB."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
from urllib.request import urlopen

import numpy as np
from PIL import Image

out = Path(__file__).resolve().parents[2] / "target/rig-view/web"
out.mkdir(parents=True, exist_ok=True)
source = out.parents[1] / "Knight.glb"
rev = "672074b73ba276876a19e8816ecdc5241817ab47"
url = ("https://raw.githubusercontent.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/"
       + rev + "/addons/kaykit_character_pack_adventures/Characters/gltf/Knight.glb")
raw = source.read_bytes() if source.exists() else urlopen(url, timeout=45).read(3659533)
if sha256(raw).hexdigest() != "60428e3abc09ba83e595d256e3af8c5c976b46cdae599f0802fc82b4a3445168":
    sys.exit("Unexpected KayKit asset")
source.write_bytes(raw)
end = 20 + struct.unpack_from("<I", raw, 12)[0]
src = json.loads(raw[20:end])
data = raw[end+8:]


def view(i):
    v = src["bufferViews"][i]
    offset = v.get("byteOffset", 0)
    return data[offset:offset+v["byteLength"]]


image = Image.open(BytesIO(view(src["images"][0]["bufferView"]))).convert("RGBA")
assert image.size == (1024, 1024)
(out / "knight.rgba").write_bytes(image.tobytes())
if "--texture-source" in sys.argv:
    (out.parent / "atlas.png").write_bytes(view(src["images"][0]["bufferView"]))
nodes = src["nodes"]
for n in nodes:
    n.pop("mesh", None)
    n.pop("skin", None)
nodes[50].update(mesh=0, skin=0)
animation = next(a for a in src["animations"] if a["name"] == "Running_A")
accessors, views, blob = [], [], bytearray()


def store(desc, block):
    blob.extend(bytes(-len(blob) % 4))
    accessors.append({**desc, "bufferView": len(views)})
    views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(block)})
    blob.extend(block)
    return len(views)-1


def copy(desc, field):
    old = src["accessors"][desc[field]]
    desc[field] = store(old, view(old["bufferView"]))


copy(src["skins"][0], "inverseBindMatrices")
for sampler in animation["samplers"]:
    for key in ("input", "output"):
        copy(sampler, key)


def array(i):
    a = src["accessors"][i]
    dtype = {5121: "u1", 5123: "<u2", 5126: "<f4"}[a["componentType"]]
    return np.frombuffer(view(a["bufferView"]), dtype=dtype).reshape(a["count"], -1)


# All six nodes have identity transforms, skin 0 and the same material.
streams = {}
indices = []
base = 0
lod = "--lod" in sys.argv
for m in [0, 10, 11, 12, 13, 14]:
    part = src["meshes"][m]["primitives"][0]
    attrs = part["attributes"]
    ix = array(part["indices"]).flatten().astype(np.uint32)
    if lod:
        import meshoptimizer
        dest = np.empty_like(ix)
        count = meshoptimizer.simplify(dest, ix, array(attrs["POSITION"]),
                                       target_index_count=len(ix)//6*3, target_error=0.03)
        ix = dest[:count]
    used, remap = np.unique(ix, return_inverse=True)
    indices.extend(base + remap)
    base += len(used)
    for name, i in attrs.items():
        streams.setdefault(name, []).append(array(i)[used])
print("vertices", base, "triangles", len(indices)//3)
attributes = {}
for name, parts in streams.items():
    values = np.concatenate(parts)
    desc = dict(src["accessors"][attrs[name]], count=base)
    if name == "POSITION":
        desc.update(min=values.min(axis=0).tolist(), max=values.max(axis=0).tolist())
    attributes[name] = store(desc, values.tobytes())
idx = store(dict(componentType=5123, count=len(indices), type="SCALAR"),
            np.asarray(indices, dtype="<u2").tobytes())
blob.extend(bytes(-len(blob) % 4))
doc = dict(asset={"version": "2.0"}, nodes=nodes, skins=src["skins"], animations=[animation],
           meshes=[{"primitives": [dict(attributes=attributes, indices=idx)]}],
           scenes=[{"nodes": [56]}], scene=0, accessors=accessors, bufferViews=views,
           buffers=[{"byteLength": len(blob)}])
header = json.dumps(doc, separators=(",", ":")).encode()
header += b" " * (-len(header) % 4)
(out / ("knight-low.glb" if lod else "knight.glb")).write_bytes(
    struct.pack("<4sIII4s", b"glTF", 2, 28+len(header)+len(blob), len(header), b"JSON") +
    header + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
