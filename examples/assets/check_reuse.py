"""Exercise the command-line incremental cooker with a trusted local cache."""
from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile
from PIL import Image

root = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    source = work / "coil.glb"
    subprocess.run([sys.executable, root / "examples/skin/fixture.py", source], check=True)

    texture = work / "atlas.png"
    Image.new("RGB",(8,8),"red").save(texture)

    def cook(name, previous=None, *, rest=False, hit=False, texture_hit=True, sampler="nearest"):
        target = work / name
        command = [sys.executable, root / "examples/assets/cook.py", source, target, "--node", "0"]
        command += ["--texture", texture, "--filter", sampler]
        if not rest:
            command += ["--clip", "0"]
        if previous:
            command += ["--reuse", previous]
        output = subprocess.check_output(command, text=True)
        assert ("reused verified mesh and clip" in output) == hit, output
        assert ("reused verified texture" in output) == (previous is not None and texture_hit), output
        print(name, output.splitlines()[-1])
        return target

    def contents(folder):
        return {p.name:p.read_bytes() for p in folder.iterdir()}

    cold = cook("cold")
    original = contents(cold)
    warm = cook("warm", cold, hit=True)
    assert contents(warm) == original
    filtered = contents(cook("filter", cold, hit=True, sampler="linear"))
    assert {k for k in original if original[k] != filtered[k]} == {"material.json"}
    Image.new("RGB",(8,8),"blue").save(texture)
    recolored = contents(cook("recolor", cold, hit=True, texture_hit=False))
    assert {k for k in original if original[k] != recolored[k]} == {
        "material.json","texture.bmas","texture-manifest.json"}
    Image.new("RGB",(8,8),"red").save(texture)
    (warm / "texture.bmas").write_bytes(bytes(len(original["texture.bmas"])))
    assert contents(cook("texture-damage", warm, hit=True, texture_hit=False)) == original
    (warm / "texture.bmas").write_bytes(original["texture.bmas"])
    rest = contents(cook("selection", cold, rest=True))
    assert rest["clip.bmas"] != original["clip.bmas"] and rest["mesh.bmas"] == original["mesh.bmas"]
    damaged = bytearray(original["clip.bmas"])
    damaged[-1] ^= 1
    (warm / "clip.bmas").write_bytes(damaged)
    assert contents(cook("corrupt", warm)) == original
    (warm / "clip.bmas").unlink()
    assert contents(cook("missing", warm)) == original
    (warm / "clip.bmas").write_bytes(original["clip.bmas"])
    (warm / "manifest.json").write_bytes(b"{}")
    assert contents(cook("malformed", warm)) == original
    # Add legal JSON whitespace without changing any accessor or binary data.
    data = bytearray(source.read_bytes())
    json_size, = struct.unpack_from("<I",data,12)
    data[20:20] = b"    "
    struct.pack_into("<II",data,8,len(data),json_size+4)
    source.write_bytes(data)
    changed = contents(cook("source", cold))
    assert json.loads(changed["manifest.json"])["dependency_sha256"] != json.loads(original["manifest.json"])["dependency_sha256"]
    assert changed["mesh.bmas"] == original["mesh.bmas"] and contents(cold) == original
