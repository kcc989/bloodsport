"""Build an original indexed, face-split glTF 2.0 cube with UV seams."""
import json
from struct import pack
import sys

positions = []
indices = []
# Front first and back last so a missing depth test changes the image.
for face in [
    [(-1, 1, 1), (-1, -1, 1), (1, -1, 1), (1, 1, 1)],
    [(1, 1, 1), (1, -1, 1), (1, -1, -1), (1, 1, -1)],
    [(-1, 1, -1), (-1, -1, -1), (-1, -1, 1), (-1, 1, 1)],
    [(-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)],
    [(-1, -1, 1), (-1, -1, -1), (1, -1, -1), (1, -1, 1)],
    [(1, 1, -1), (1, -1, -1), (-1, -1, -1), (-1, 1, -1)],
]:
    indices.extend(len(positions) + i for i in [0, 1, 2, 0, 2, 3])
    positions.extend(face)
binary = b"".join(pack("<3f", *p) for p in positions)
binary += pack("<8f", 0, 0, 0, 1, 1, 1, 1, 0) * 6
binary += pack("<36H", *indices)
meta = {
    "asset": {"version": "2.0"},
    "buffers": [{"byteLength": len(binary)}],
    "bufferViews": [
        {"buffer": 0, "byteLength": 288},
        {"buffer": 0, "byteOffset": 288, "byteLength": 192},
        {"buffer": 0, "byteOffset": 480, "byteLength": 72},
    ],
    "accessors": [
        {"bufferView": 0, "componentType": 5126, "count": 24, "type": "VEC3",
         "min": [-1, -1, -1], "max": [1, 1, 1]},
        {"bufferView": 1, "componentType": 5126, "count": 24, "type": "VEC2"},
        {"bufferView": 2, "componentType": 5123, "count": 36, "type": "SCALAR"},
    ],
    "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2}]}],
    "nodes": [{"mesh": 0}], "scenes": [{"nodes": [0]}], "scene": 0,
}
data = json.dumps(meta, separators=(",", ":")).encode()
data += b" " * (-len(data) % 4)
sys.stdout.buffer.write(pack("<4sIII4s", b"glTF", 2, 28 + len(data) + len(binary),
                             len(data), b"JSON") + data + pack("<I4s", len(binary), b"BIN\0") + binary)
