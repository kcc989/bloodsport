"""Verify source excerpts and explicit glTF adapter substitutions against the vendored Bloodshot snapshot."""
import hashlib
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
vendor = root / "vendor/bloodshot"
core = here / "geometry_rig"
sources = {}
for row in (here / "sources.sha256").read_text().splitlines():
    digest, path = row.split()
    data = (vendor / path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        sys.exit(f"Bloodshot changed, review extraction ranges for {path}")
    sources[Path(path).stem] = data.decode().splitlines(keepends=True)


GLTF_EDITS = [
    ('    alphaMode: Option<str>', '    alphaMode: Option<str>\n    alphaCutoff: f32 = 0.5'),
    ('POSITION: u64, NORMAL: Option<u64>, TEXCOORD_0: Option<u64>',
     'POSITION: u64, NORMAL: Option<u64>, TEXCOORD_0: Option<u64>, TEXCOORD_1: Option<u64>'),
    (
        '@derive(Copy, std.Json)\npriv struct GlbTextureInfo { index: u64, texCoord: u64 = 0, scale: f32 = 1.0, strength: f32 = 1.0 }',
        '@derive(std.Json)\npriv struct GlbTextureInfo { index: u64, texCoord: u64 = 0, scale: f32 = 1.0, strength: f32 = 1.0, extensions: Option<UVExtensions> }',
    ),
    ('priv struct GlbImage { bufferView: u64, mimeType: str, uri: Option<str> }',
     'priv struct GlbImage { bufferView: Option<u64>, mimeType: str = "", uri: Option<str> }'),
    (
        '    bufferView: u64, byteOffset: u64 = 0, componentType:',
        '    bufferView: u64 = 18446744073709551615, byteOffset: u64 = 0, componentType:',
    ),
    (
        '    let n = pos.count',
        '    triangles_from_stream(doc,data,prim,pos)?\n}\n\npriv fn triangles_from_stream(doc: GlbRoot, data: [u8], prim: GlbPrimitive, pos: GlbStream) -> Mesh3D fails { Error } {\n    let n = pos.count',
    ),
    (
        '        mesh.vertex(glb_vec(data,pos,i)?,axis,u,v)',
        '        let point = if pos.bytes == 0 { v3(0.0,0.0,0.0) } else { glb_vec(data,pos,i)? }\n        mesh.vertex(point,axis,u,v)',
    ),
]


def extract(name, *ranges):
    # Inclusive, one-based ranges. Retain the original namespace and visibility.
    lines = sources[name]
    parts = ["".join(lines[start - 1:end]) for start, end in ranges]
    expected = "\n".join(parts)
    if name == "gltf3d":
        # Texture extensions, optional image fields and accessor view, explicit stream injection, implicit zero base.
        for old, new in GLTF_EDITS:
            if expected.count(old) != 1:
                sys.exit("Review glTF adapter against upstream")
            expected = expected.replace(old, new)
    if (core / (name + ".blood")).read_bytes() != expected.encode():
        sys.exit(f"Source excerpt changed: {name}")


extract("codec", (3, 3), (24, 28))
extract("asset_cache", (25, 25), (28, 31), (33, 45), (55, 79), (124, 127), (168, 222))
extract("bones", (1, len(sources["bones"])))
extract("math3", (6, 26), (158, 200))
extract("skin_glb", (6, 228))
extract("skin", (8, 8), (259, 280))
extract("transform3d", (3, 17), (64, 72), (108, 143))
extract("mesh3d", (3, 3), (10, 10), (28, 37), (202, 206))
extract("gltf3d", (7, 7), (11, 30), (39, 140), (314, 425), (451, 478), (538, 606))
extract("scene3d", (4, 7))
extract("puppet", (1, len(sources["puppet"])))
extract("puppet_graph", (1, len(sources["puppet_graph"])))
extract("viewfinder", (4, 6))
extract("viewer_pick", (4,4), (56,62), (212,227))
extract("math", (3, 12), (25, 51), (67, 104), (333, 336))

# The glTF adapter keeps the Hermite basis and replaces the color-only clamp.
hermite = (here / "hermite.blood").read_text()
for start, end in [(15,16), (82,86)]:
    if "".join(sources["curve"][start-1:end]) not in hermite:
        sys.exit("Source excerpt changed: cubic Hermite interpolation")

# Preserve Bloodshot's image checks while returning a byte range to the caller.
scene = (here / "scene.blood").read_text()
image_checks = "".join(sources["gltf3d"][165:179])
image_checks = image_checks.replace("    let image = doc.images[source]\n", "")
image_checks = image_checks.replace("image.bufferView", "view_id")
if image_checks not in scene:
    sys.exit("Source excerpt changed: embedded image validation")
if "".join(sources["gltf3d"][623:629]) not in scene:
    sys.exit("Source excerpt changed: external glTF buffer matching")
if "".join(sources["gltf3d"][398:412]) not in (here / "sparse.blood").read_text():
    sys.exit("Source excerpt changed: normal reconstruction after sparse positions")
if scene.count("".join(sources["gltf3d"][175:179])) != 2:
    sys.exit("Source excerpt changed: external and embedded image signatures")

# Remove disk access. Keep Bloodshot's interleaved layout and validation.
mesh_cache = (here / "mesh_cache.blood").read_text()
for start, end in [(249, 290), (298, 337)]:
    if "".join(sources["asset_cache"][start-1:end]) not in mesh_cache:
        sys.exit("Source excerpt changed: BMAS mesh codec")
