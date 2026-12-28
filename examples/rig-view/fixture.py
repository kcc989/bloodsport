"""An original articulated survey robot. Distances in meters, time in seconds."""
import json
import struct
import sys

positions, joints, weights, uvs, indices = [], [], [], [], []
nodes, pivots, channels = [], [], []


def joint(name, pivot, parent=None):
    i = len(nodes)
    base = (0, 0, 0)
    if parent is not None:
        nodes[parent].setdefault("children", []).append(i)
        base = pivots[parent]
    nodes.append(dict(name=name, translation=[v-b for v, b in zip(pivot, base)]))
    pivots.append(pivot)
    return i


def box(j, center, size, paint, blend=None):
    # Eight shared corners. The renderer shades hard edges from derivatives.
    first = len(positions)
    for k in range(8):
        positions.append([c + d * (0.5 if k & (1 << a) else -0.5)
                          for a, (c, d) in enumerate(zip(center, size))])
        mixed = blend is not None and k & 2
        joints.append([j, blend if mixed else 0, 0, 0])
        weights.append([0.5, 0.5, 0, 0] if mixed else [1, 0, 0, 0])
        uvs.append([(paint+0.5)/5, 0.5])
    for a, b, c, d in [(4, 5, 7, 6), (1, 0, 2, 3), (0, 4, 6, 2),
                       (5, 1, 3, 7), (6, 7, 3, 2), (0, 1, 5, 4)]:
        indices.extend(first + v for v in [a, b, c, a, c, d])


root = joint("pelvis", (0, 0.95, 0))
torso = joint("chest", (0, 1.16, 0), root)
head = joint("visor", (0, 1.78, 0), torso)
box(root, (0, 1.01, 0), (0.61, 0.24, 0.41), 0)
box(root, (0, 1.18, 0), (0.42, 0.20, 0.32), 3, torso)
box(torso, (0, 1.49, 0), (0.77, 0.53, 0.46), 2)
box(torso, (0, 1.52, 0.24), (0.58, 0.25, 0.05), 1)
box(torso, (0, 1.54, 0.27), (0.26, 0.06, 0.03), 4)
box(torso, (0, 1.81, 0), (0.29, 0.15, 0.25), 0)
box(head, (0, 2.04, 0), (0.76, 0.41, 0.51), 1)
box(head, (0, 2.04, 0.23), (0.68, 0.29, 0.10), 4)
box(head, (0.18, 2.32, 0), (0.035, 0.20, 0.04), 0)
box(head, (0.18, 2.42, 0), (0.11, 0.09, 0.11), 3)
for side in (-1, 1):
    x = side*0.54
    box(head, (side*0.15, 2.05, 0.29), (0.09, 0.14, 0.04), 3)
    arm = joint("shoulder", (x, 1.62, 0), torso)
    wrist = joint("elbow", (x, 1.20, 0), arm)
    box(arm, (x, 1.62, 0), (0.28, 0.28, 0.35), 3)
    box(arm, (x, 1.37, 0), (0.17, 0.34, 0.20), 0)
    box(wrist, (x, 1.05, 0), (0.26, 0.38, 0.30), 2)
    box(wrist, (x, 0.79, 0), (0.23, 0.16, 0.25), 1)
    leg = joint("hip", (0.19*side, 0.94, 0), root)
    shin = joint("knee", (0.19*side, 0.52, 0), leg)
    box(leg, (side*0.19, 0.76, 0), (0.24, 0.35, 0.26), 2)
    box(shin, (side*0.19, 0.52, 0), (0.21, 0.18, 0.23), 0)
    box(shin, (side*0.19, 0.34, 0), (0.25, 0.30, 0.28), 3)
    box(shin, (side*0.19, 0.13, 0.055), (0.29, 0.19, 0.47), 4)
    # Authored XYZW keys. Interpolation and FK belong to Bloodshot.
    high = (0, 0, side*0.8660254, 0.5)
    low = (0, 0, side*0.1736482, 0.98480775)
    rest = (0, 0, 0, 1)
    bent = (0, 0, side*0.3826834, 0.9238795)
    channels.append((arm, [low, high, low, rest, low] if side == 1 else [low, rest, low, high, low]))
    channels.append((wrist, [rest, bent, rest, bent, rest]))
    flex = (0.1950903, 0, 0, 0.9807853)
    channels.append((leg, [rest, flex, rest, rest, rest] if side == 1 else [rest, rest, rest, flex, rest]))
    channels.append((shin, [rest, (-0.1950903, 0, 0, 0.9807853), rest, rest, rest]
                     if side == 1 else [rest, rest, rest, (-0.1950903, 0, 0, 0.9807853), rest]))
channels.append((head, [rest, (0, 0.258819, 0, 0.9659258), rest, (0, -0.258819, 0, 0.9659258), rest]))
channels.append((torso, [rest, (0, 0, -0.0871557, 0.9961947), rest, (0, 0, 0.0871557, 0.9961947), rest]))

binary = bytearray()
views, accessors = [], []


def stream(kind, fmt, rows, bounds=False):
    start = len(binary)
    for row in rows:
        binary.extend(struct.pack("<"+fmt, *row))
    i = len(views)
    views.append(dict(buffer=0, byteOffset=start, byteLength=len(binary)-start))
    a = dict(bufferView=i, componentType={"f": 5126, "B": 5121, "H": 5123}[fmt[-1]],
             count=len(rows), type=kind)
    if bounds:
        a.update(min=list(map(min, zip(*rows))), max=list(map(max, zip(*rows))))
    accessors.append(a)
    while len(binary) % 4:
        binary.append(0)
    return i


attrs = dict(POSITION=stream("VEC3", "3f", positions, True), TEXCOORD_0=stream("VEC2", "2f", uvs),
             JOINTS_0=stream("VEC4", "4B", joints), WEIGHTS_0=stream("VEC4", "4f", weights))
primitive = dict(attributes=attrs, indices=stream("SCALAR", "H", [(i,) for i in indices]))
bind = stream("MAT4", "16f", [[1,0,0,0,0,1,0,0,0,0,1,0,-x,-y,-z,1] for x,y,z in pivots])
times = stream("SCALAR", "f", [(0,), (.5,), (1,), (1.5,), (2,)], True)
animation = dict(samplers=[], channels=[])
for i, (node, keys) in enumerate(channels):
    animation["samplers"].append(dict(input=times, output=stream("VEC4", "4f", keys)))
    animation["channels"].append(dict(sampler=i, target=dict(node=node, path="rotation")))
meta = dict(asset=dict(version="2.0"), nodes=nodes+[dict(mesh=0,skin=0)],
            skins=[dict(joints=list(range(len(nodes))), inverseBindMatrices=bind)],
            scenes=[dict(nodes=[0, len(nodes)])], scene=0, animations=[animation],
            meshes=[dict(primitives=[primitive])], buffers=[dict(byteLength=len(binary))],
            bufferViews=views, accessors=accessors)
data = json.dumps(meta, separators=(",", ":")).encode()
data += b" " * (-len(data) % 4)
sys.stdout.buffer.write(struct.pack("<4sIII4s", b"glTF", 2, 28+len(data)+len(binary),
                                    len(data), b"JSON") + data + struct.pack("<I4s", len(binary), b"BIN\0") + binary)
