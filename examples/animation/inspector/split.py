"""Split only the three hash-verified inspector inputs inside the temporary stage."""
import json
from pathlib import Path
import struct

for name in ["CesiumMan", "RiggedFigure", "Fox"]:
    data = Path("web",name+".glb").read_bytes()
    end = 20+struct.unpack_from("<I",data,12)[0]
    doc = json.loads(data[20:end])
    buf, = doc["buffers"]
    buf["uri"] = name+".bin"
    payload = data[end+8:][:buf["byteLength"]]
    assert len(payload)==buf["byteLength"]
    Path("web",name+".gltf").write_text(json.dumps(doc,separators=(",",":")))
    Path("web",buf["uri"]).write_bytes(payload)
