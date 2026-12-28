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
doc["extensionsUsed"] = ["KHR_texture_transform"]
doc["materials"][1]["pbrMetallicRoughness"]["baseColorTexture"] = {
    "index":0, "extensions":{"KHR_texture_transform":{"scale":[-1,0.5],"offset":[1,0.25]}}}
write("mapped", doc, chunk)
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

source = Path("SimpleSparseAccessor.gltf").read_text()
bin_data = Path("SimpleSparseAccessor.bin").read_bytes()
for size, fmt, component in [(1, "B", 5121), (2, "H", 5123), (4, "I", 5125)]:
    doc = json.loads(source)
    del doc["buffers"][0]["uri"]
    doc["accessors"][1]["sparse"]["indices"]["componentType"] = component
    doc["bufferViews"][2]["byteLength"] = 3*size
    buf = bin_data[:240] + struct.pack("<3"+fmt, 8, 10, 12)
    buf += bytes(-len(buf) % 4)
    doc["bufferViews"][3]["byteOffset"] = len(buf)
    buf += bin_data[248:]
    doc["buffers"][0]["byteLength"] = len(buf)
    write(f"sparse{size}", doc, struct.pack("<I4s", len(buf), b"BIN")+buf)
for i in range(6):
    doc = json.loads(source)
    patch = doc["accessors"][1]["sparse"]
    if i == 0:
        patch["count"] = 0
    elif i == 1:
        patch["count"] = 15
    elif i == 2:
        patch["indices"]["byteOffset"] = 1
    elif i == 3:
        patch["values"]["byteOffset"] = 4
    elif i == 4:
        doc["bufferViews"][2]["byteStride"] = 4
    else:
        patch["indices"]["componentType"] = 5126
    Path(f"badPatch{i}.gltf").write_text(json.dumps(doc))

# Unspecified positions start at zero. The original dense view is still
# present in the file, so accidentally using view zero must not pass.
for i in range(6):
    doc = json.loads(source)
    a = doc["accessors"][1]
    del a["bufferView"], a["byteOffset"]
    if i == 1:
        a["byteOffset"] = 4
    elif i == 2:
        a["count"] = 1048577
    elif i == 3:
        a["componentType"] = 5123
    elif i == 4:
        a["bufferView"] = 18446744073709551615
    elif i == 5:
        del a["sparse"]
    Path(f"zero{i}.gltf").write_text(json.dumps(doc))
    if i == 0:
        del doc["buffers"][0]["uri"]
        write("zero", doc, struct.pack("<I4s", len(bin_data), b"BIN")+bin_data)

doc, chunk = read("BoxTextured")
doc["images"] = [{"uri": "CesiumLogoFlat.png", "mimeType": "image/jpeg"}]
write("wrongMime", doc, chunk)
for i, entry in enumerate([{}, {"uri": ""}, {"uri": "x", "mimeType": "text/plain"},
                           {"uri": "x" * 4097}, {"uri": "x", "bufferView": 3}]):
    doc["images"] = [entry]
    write(f"badUri{i}", doc, chunk)

# Exercise channel interpretation independently of sample artwork. UV1
# uses a normalized UNSIGNED_SHORT pair with its own view, separate from UV0.
doc, chunk = read("BoxTextured")
start = len(chunk)-8
pairs = struct.pack("<HH",65535,0)*24
doc["bufferViews"].append(dict(buffer=0,byteOffset=start,byteLength=len(pairs)))
doc["buffers"][0]["byteLength"] = start+len(pairs)
doc["accessors"].append(dict(bufferView=len(doc["bufferViews"])-1,count=24,
                             componentType=5123,normalized=True,type="VEC2"))
chunk = struct.pack("<I",start+len(pairs))+chunk[4:]+pairs
attrs = doc["meshes"][0]["primitives"][0]["attributes"]
attrs["TEXCOORD_1"] = len(doc["accessors"])-1
doc["extensionsUsed"] = ["KHR_texture_transform"]
mat = doc["materials"][0]
mat["normalTexture"] = dict(index=0,scale=0.4,texCoord=1)
mat["occlusionTexture"] = dict(index=0,strength=0.25)
pbr = mat["pbrMetallicRoughness"]
pbr["baseColorTexture"] = dict(index=0,extensions={"KHR_texture_transform":
    {"texCoord":1,"offset":[0.25,0.125],"scale":[0.5,1]}})
pbr["metallicRoughnessTexture"] = dict(index=0,texCoord=1,extensions={
    "KHR_texture_transform":{"texCoord":0,"offset":[0,0.5]}})
pbr.update(metallicFactor=0.75,roughnessFactor=0.5)
write("channels",doc,chunk)
for i,change in enumerate([{"strength":2},{"texCoord":2},{"index":9},
                           {"extensions":{"KHR_texture_transform":{"scale":[]}}}]):
    mat["occlusionTexture"] = dict(index=0) | change
    write(f"badSlot{i}",doc,chunk)
mat["occlusionTexture"] = dict(index=0,texCoord=1)
doc["accessors"][-1]["count"] = 23
write("badSlot4",doc,chunk)
del attrs["TEXCOORD_1"]
write("badSlot5",doc,chunk)
