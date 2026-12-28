"""Original open-ended fluted shell, 17-joint chain. No external asset files."""
import json
import math
import struct
import sys
from pathlib import Path

blob = bytearray()
views, accessors = [], []


def stream(rows, shape, code="f", bounds=False):
    while len(blob) % 4:
        blob.append(0)
    offset = len(blob)
    pack = struct.Struct("<" + code * len(rows[0]))
    for row in rows:
        blob.extend(pack.pack(*row))
    views.append(dict(buffer=0, byteOffset=offset, byteLength=len(blob) - offset))
    entry = dict(bufferView=len(views)-1, type=shape, count=len(rows),
                 componentType={"f": 5126, "H": 5123, "B": 5121}[code])
    if bounds:
        entry.update(min=list(map(min, zip(*rows))), max=list(map(max, zip(*rows))))
    accessors.append(entry)
    return len(accessors)-1


sides, spans = 40, 256
positions, normals, tangents, uv, ids, weights, indices = ([] for _ in range(7))
for row in range(spans+1):
    u = row/spans
    radius = 0.25 + 0.07*math.sin(math.pi*u) + 0.018*math.cos(32*math.pi*u)
    slope = (0.07*math.pi*math.cos(math.pi*u) - 0.018*32*math.pi*math.sin(32*math.pi*u))/4
    inv = 1/math.sqrt(1+slope*slope)
    joint = min(15, row//16)
    f = u*16-joint
    for col in range(sides):
        theta = math.tau*col/sides
        y, z = math.cos(theta), math.sin(theta)
        positions.append((4*u-2, radius*y, radius*z))
        normals.append((-slope*inv, y*inv, z*inv))
        tangents.append((inv, slope*y*inv, slope*z*inv, -1))
        uv.append((u, col/sides))
        ids.append((joint, joint+1, 0, 0))
        weights.append((1-f, f, 0, 0))
        if row < spans:
            a = row*sides+col
            b = row*sides+(col+1)%sides
            indices.extend((v,) for v in (a,b,a+sides,b,b+sides,a+sides))

attributes = dict(POSITION=stream(positions, "VEC3", bounds=True),
                  NORMAL=stream(normals, "VEC3"), TANGENT=stream(tangents, "VEC4"),
                  TEXCOORD_0=stream(uv, "VEC2"), JOINTS_0=stream(ids, "VEC4", "B"),
                  WEIGHTS_0=stream(weights, "VEC4"))
primitive = dict(attributes=attributes, indices=stream(indices, "SCALAR", "H"))
# Node 0 is the mesh. Joint 0 is node 17, joint 16 is node 1.
nodes = [dict(mesh=0, skin=0)]
for i in range(1, 18):
    node = dict(translation=[-2 if i == 17 else 0.25, 0, 0])
    if i > 1:
        node["children"] = [i-1]
    nodes.append(node)
matrices = [(1,0,0,0, 0,1,0,0, 0,0,1,0, 2-j/4,0,0,1) for j in range(17)]
skin = dict(joints=list(range(17, 0, -1)), inverseBindMatrices=stream(matrices, "MAT4"))
times = stream([(0,), (1,), (2,), (3,), (4,)], "SCALAR", bounds=True)
samplers, channels = [], []
for j in range(17):
    angle = 1.02*math.cos(math.tau*(j+0.5)/16)
    if j:
        angle -= 1.02*math.cos(math.tau*(j-0.5)/16)
    keys = [(0,0,math.sin(a/2),math.cos(a/2)) for a in (0,angle,0,-angle,0)]
    channels.append(dict(sampler=j, target=dict(node=17-j, path="rotation")))
    samplers.append(dict(input=times, output=stream(keys, "VEC4")))
channels.append(dict(sampler=17, target=dict(node=17, path="translation")))
samplers.append(dict(input=times, output=stream([(x,0,0) for x in (-2,-1.5,-2,-1.5,-2)], "VEC3")))
doc = dict(asset=dict(version="2.0"), buffers=[dict(byteLength=len(blob))],
           bufferViews=views, accessors=accessors, meshes=[dict(primitives=[primitive])],
           nodes=nodes, skins=[skin], animations=[dict(samplers=samplers, channels=channels)],
           scenes=[dict(nodes=[0,17])], scene=0)
if "--pair" in sys.argv[2:]:
    # Append a second independently animated chain under a scaled, rotated
    # parent. The mesh, inverse binds, and sampler buffers are shared.
    nodes.append(dict(mesh=0, skin=1))
    for node in nodes[1:18]:
        copy = node.copy()
        if "children" in copy:
            copy["children"] = [child+18 for child in copy["children"]]
        nodes.append(copy)
    nodes.append(dict(children=[35], translation=[3, 0, 0],
                      rotation=[0, 0, math.sqrt(0.5), math.sqrt(0.5)], scale=[1, 0.75, 1]))
    doc["scenes"][0]["nodes"].extend([18, 36])
    doc["skins"].append(dict(joints=list(range(35, 18, -1)),
                             inverseBindMatrices=skin["inverseBindMatrices"]))
    second = [dict(sampler=c["sampler"], target=dict(node=c["target"]["node"]+18,
                                                     path=c["target"]["path"])) for c in channels]
    doc["animations"].append(dict(samplers=samplers, channels=second))
data = json.dumps(doc, separators=(",", ":")).encode()
data += b" " * (-len(data) % 4)
Path(sys.argv[1]).write_bytes(struct.pack("<4sIII4s", b"glTF", 2, len(data)+len(blob)+28,
                                        len(data), b"JSON") + data + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
