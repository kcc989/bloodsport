"""Append three clips from the same pinned Knight to the rig viewer's running mesh."""
from pathlib import Path
import json
import runpy
import shutil
import struct
import sys

out = Path(sys.argv[1])
kit = json.loads((out / "sdk/sdk.lock.json").read_text())
assert set(kit["packages"]) == set(json.loads((out / "web/conformance.json").read_text())["packages"])
members = ["app"] + ["sdk/" + p["path"] for p in kit["packages"].values()]
(out / "workspace.blood").write_text('Workspace {toolchain:"0.0.25",members:' + json.dumps(members) + '}')

# Reuse the exact mesh remapping and atlas export, including its source checksum.
scene = runpy.run_path("examples/rig-view/knight.py")
assert [len(v) for v in scene["streams"]["POSITION"]] == [486,486,1141,727,438,438]
doc, blob = scene["doc"], scene["blob"]
for name in ("Walking_A", "Walking_Backwards", "Jump_Idle"):
    clip = next(a for a in scene["src"]["animations"] if a["name"] == name)
    for sampler in clip["samplers"]:
        for channel in ("input", "output"):
            scene["copy"](sampler, channel)
    doc["animations"].append(clip)
blob.extend(bytes(-len(blob) % 4))
doc["buffers"][0]["byteLength"] = len(blob)
header = json.dumps(doc, separators=(",", ":")).encode()
header += b" " * (-len(header) % 4)
(out / "web/steps.glb").write_bytes(
    struct.pack("<4sIII4s", b"glTF", 2, 28+len(header)+len(blob), len(header), b"JSON") +
    header + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
shutil.copy(scene["out"] / "knight.rgba", out / "web")
