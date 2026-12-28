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
mixed = "--mixed" in sys.argv
coarse = []
for m in [0, 10, 11, 12, 13, 14]:
    part = src["meshes"][m]["primitives"][0]
    attrs = part["attributes"]
    ix = array(part["indices"]).flatten().astype(np.uint32)
    if lod or mixed:
        import meshoptimizer
        dest = np.empty_like(ix)
        count = meshoptimizer.simplify(dest, ix, array(attrs["POSITION"]),
                                       target_index_count=len(ix)//6*3, target_error=0.03)
        if mixed:
            assert not lod and np.isin(dest[:count],ix).all()
            # Simplify inside each source primitive and reuse full vertex
            # rows, so no joint, normal or atlas seam is re-authored.
            assert part["material"]==0 and count>0 and count%3==0
            used=np.unique(ix)
            remapped=np.searchsorted(used,dest[:count])
            for channel in ("POSITION","NORMAL","TEXCOORD_0","JOINTS_0","WEIGHTS_0"):
                values=array(attrs[channel])
                assert np.array_equal(values[used][remapped],values[dest[:count]])
            coarse.extend(base + remapped)
        else:
            ix = dest[:count]
    used, remap = np.unique(ix, return_inverse=True)
    indices.extend(base + remap)
    base += len(used)
    for name, i in attrs.items():
        streams.setdefault(name, []).append(array(i)[used])
if mixed:
    print("coarse indices",len(coarse))
    (out / "coarse.bin").write_bytes(np.asarray(coarse,dtype="<u4").tobytes())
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
paint = "--paint" in sys.argv
frames = paint or "--frames" in sys.argv
if paint:
    # Original companion maps keyed to the licensed atlas. glTF uses G/B for
    # roughness/metallic. Vary both independently with the underlying pigment.
    rgb = np.asarray(image.resize((256,256)))[:,:,:3].astype(np.int32)
    mr = np.full((256,256,4),255,dtype="u1")
    mr[:,:,0] = 0
    mr[:,:,1] = 224 - rgb[:,:,0]//2
    mr[:,:,2] = 60 + rgb[:,:,1]*3//4
    (out / "metal-rough.rgba").write_bytes(mr.tobytes())
    emit = np.full_like(mr,255)
    emit[:,:,:3] = np.where(rgb[:,:,:1]>=120,[128,64,32],[24,12,6])
    (out / "emissive.rgba").write_bytes(emit.tobytes())
    # A small periodic dimple texture in the authored brush frame.
    y,x = np.mgrid[0:64,0:64]*np.pi/8
    normal_map = np.stack([.43*np.sin(x)*np.cos(y),.43*np.cos(x)*np.sin(y),
                           np.ones_like(x)],axis=2)
    normal_map /= np.linalg.norm(normal_map,axis=2,keepdims=True)
    pixels = np.full((64,64,4),255,dtype="u1")
    pixels[:,:,:3] = np.rint((normal_map+1)*127.5)
    (out / "detail.rgba").write_bytes(pixels.tobytes())
morph = frames or "--morph" in sys.argv
if morph:
    # Two original mesh-local shape channels for the existing CC0 clip.
    # No transformed positions, palette or CPU answers are baked into the GLB.
    xyz = np.concatenate(streams["POSITION"])
    high = np.clip((xyz[:,1]-1.0)/0.48, 0, 1)
    wide, tall = np.zeros_like(xyz), np.zeros_like(xyz)
    wide[:,0] = xyz[:,0]*high*0.52
    wide[:,2] = xyz[:,2]*high*0.36
    tall[:,1] = np.maximum(xyz[:,1]-0.5,0)*0.27
    targets = []
    if frames:
        # Right-multiply inverse binds by a mirrored, nonuniform mesh scale.
        # glTF matrices are column-major, hence the scale along the first axis.
        inv = np.frombuffer(blob, "<f4", count=41*16).reshape(-1,4,4)
        inv *= np.array([-1.08,0.92,1.25,1],dtype="<f4")[None,:,None]
        del inv
        def unit(v):
            return v/np.linalg.norm(v,axis=1,keepdims=True)
        normal = unit(np.concatenate(streams["NORMAL"]))
        # A projected horizontal brush direction, independent of atlas UV seams.
        axis = np.tile(np.array([1,0,0],dtype="<f4"),(base,1))
        axis[np.abs(normal[:,0])>.99] = [0,0,1]
        tangent = unit(axis-normal*np.sum(axis*normal,axis=1,keepdims=True))
        hand = np.where(xyz[:,0]<0,-1,1).astype("<f4")
        frame = np.column_stack((tangent,hand))
        attributes["TANGENT"] = store(dict(componentType=5126,count=base,type="VEC4"),frame.tobytes())
    for delta in (wide,tall):
        v = store(dict(componentType=5126,count=base,type="VEC3",
                       min=delta.min(axis=0).tolist(),max=delta.max(axis=0).tolist()),delta.tobytes())
        targets.append({"POSITION":v})
        if frames:
            # The Jacobian of each shape maps tangents forward and normals
            # by its inverse transpose. The GPU still has to apply the skin.
            jac = np.tile(np.eye(3,dtype="<f4"),(base,1,1))
            if delta is wide:
                slope = ((high>0)&(high<1))/.48
                jac[:,0,0] += high*.52
                jac[:,2,2] += high*.36
                jac[:,0,1] = slope*xyz[:,0]*.52
                jac[:,2,1] = slope*xyz[:,2]*.36
            else:
                jac[:,1,1] += (xyz[:,1]>.5)*.27
            for channel,axis,matrix in (("NORMAL",normal,np.linalg.inv(jac).transpose(0,2,1)),
                                        ("TANGENT",tangent,jac)):
                d = unit(np.einsum("ijk,ik->ij",matrix,axis))-axis
                assert np.isfinite(d).all() and np.max(np.abs(d))>.01
                targets[-1][channel] = store(dict(componentType=5126,count=base,type="VEC3"),d.tobytes())
    times = np.asarray([0,.2,.4,.6,.8],dtype="<f4")
    weights = np.asarray([[0,0],[1,-.35],[.4,.4],[-.45,1],[0,0]],dtype="<f4")
    t = store(dict(componentType=5126,count=5,type="SCALAR",min=[0],max=[float(times[-1])]),times.tobytes())
    w = store(dict(componentType=5126,count=10,type="SCALAR"),weights.tobytes())
    animation["channels"].append(dict(sampler=len(animation["samplers"]),target=dict(node=50,path="weights")))
    animation["samplers"].append(dict(input=t,output=w,interpolation="LINEAR"))
blob.extend(bytes(-len(blob) % 4))
doc = dict(asset={"version": "2.0"}, nodes=nodes, skins=src["skins"], animations=[animation],
           meshes=[{"primitives": [dict(attributes=attributes, indices=idx)]}],
           scenes=[{"nodes": [56]}], scene=0, accessors=accessors, bufferViews=views,
           buffers=[{"byteLength": len(blob)}])
if morph:
    doc["meshes"][0]["primitives"][0]["targets"] = targets
header = json.dumps(doc, separators=(",", ":")).encode()
header += b" " * (-len(header) % 4)
(out / ("paint.glb" if paint else "frames.glb" if frames else "morph.glb" if morph else "knight-low.glb" if lod else "knight.glb")).write_bytes(
    struct.pack("<4sIII4s", b"glTF", 2, 28+len(header)+len(blob), len(header), b"JSON") +
    header + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
