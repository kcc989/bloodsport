"""Build a slimmer shell that bends the other way from the local GLB fixture."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import json
from pathlib import Path
import struct

data = Path("input.glb").read_bytes()
size, = struct.unpack_from("<I", data, 12)
doc = json.loads(data[20:20+size])
blob = bytearray(data[28+size:])


def adjust(index, fields, scale):
    item = doc["accessors"][index]
    view = doc["bufferViews"][item["bufferView"]]
    width = {"VEC3": 3, "VEC4": 4}[item["type"]]
    assert item["componentType"] == 5126 and view["byteLength"] == 4 * width * item["count"]
    for row in range(item["count"]):
        for field in fields:
            offset = view["byteOffset"] + (row * width + field) * 4
            value, = struct.unpack_from("<f", blob, offset)
            struct.pack_into("<f", blob, offset, value * scale)
    for bound in ("min", "max"):
        if bound in item:
            assert scale > 0
            for field in fields:
                item[bound][field] *= scale


adjust(doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"], (1, 2), .5)
anim = doc["animations"][0]
for channel in anim["channels"]:
    if channel["target"]["path"] == "rotation":
        adjust(anim["samplers"][channel["sampler"]]["output"], (2,), -1)
meta = json.dumps(doc, separators=(",", ":")).encode()
meta += b" " * (-len(meta) % 4)
Path("variant.glb").write_bytes(struct.pack("<4sIII4s", b"glTF", 2, len(meta)+len(blob)+28,
                                            len(meta), b"JSON") + meta + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
