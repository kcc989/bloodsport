"""Generate temporary conformance cases from the hash-checked samples."""
import json
from pathlib import Path
import struct


def read(name):
    data = Path(name + ".glb").read_bytes()
    end = 20 + struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:end]), data[end:]


def write(name, doc, chunk):
    body = json.dumps(doc).encode()
    body += b" " * (-len(body) % 4)
    head = struct.pack("<4sIII4s", b"glTF", 2, 20+len(body)+len(chunk), len(body), b"JSON")
    Path(name + ".glb").write_bytes(head + body + chunk)


doc, chunk = read("BoxTextured")
doc["materials"].append({"pbrMetallicRoughness": {"baseColorFactor": [0.25, 1, 1, 0.5]}})
parts = doc["meshes"][0]["primitives"]
parts.append(dict(parts[0], material=1))
doc["nodes"].append({"mesh": 0, "translation": [0, 2, 0]})
doc["nodes"][0]["children"].append(2)
doc["scenes"].append({"nodes": []})
write("multiple", doc, chunk)
for i in range(8):
    doc, chunk = read("BoxTextured")
    if i == 0:
        doc["scenes"][0]["nodes"].append(1)
    elif i == 1:
        doc["images"][0]["mimeType"] = "image/jpeg"
    elif i == 2:
        doc["bufferViews"][3]["byteOffset"] = len(chunk)
    elif i == 3:
        doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"] = [1, 1, 2, 1]
    elif i == 4:
        doc["samplers"][0]["wrapT"] = 0
    elif i == 5:
        doc["meshes"][0]["primitives"][0]["material"] = 1
    elif i == 6:
        doc["extensionsRequired"] = ["unsupported"]
    else:
        doc["images"][0]["uri"] = "external.png"
    write(f"bad{i}", doc, chunk)

for bits, code, component in [(8, "B", 5121), (16, "H", 5123)]:
    doc, chunk = read("BoxVertexColors")
    doc["accessors"][3] = dict(bufferView=2, componentType=component,
                              normalized=True, type="VEC4", count=24)
    data = struct.pack("<4"+code, 0, (1 << bits)-1, 0, 1 << (bits-1)) * 24
    doc["bufferViews"].append(dict(buffer=0, byteOffset=len(chunk)-8, byteLength=len(data)))
    size = len(chunk)-8+len(data)
    doc["buffers"][0]["byteLength"] = size
    write(f"rgba{bits}", doc, struct.pack("<I", size)+chunk[4:]+data)

doc, chunk = read("BoxTextured")
doc["buffers"][0]["uri"] = "parts/box.bin"
Path("external.gltf").write_text(json.dumps(doc))
Path("box.bin").write_bytes(chunk[8:8+doc["buffers"][0]["byteLength"]])

doc, chunk = read("BoxVertexColors")
bad = bytearray(chunk)
struct.pack_into("<f", bad, 8 + doc["bufferViews"][1]["byteOffset"] + doc["accessors"][3]["byteOffset"], 1.25)
write("badColor", doc, bad)
