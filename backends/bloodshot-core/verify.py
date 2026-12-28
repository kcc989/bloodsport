"""Verify exact source excerpts against the vendored Bloodshot snapshot."""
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


def extract(name, *ranges):
    # Inclusive, one-based ranges. Retain the original namespace and visibility.
    lines = sources[name]
    parts = ["".join(lines[start - 1:end]) for start, end in ranges]
    if (core / (name + ".blood")).read_bytes() != "\n".join(parts).encode():
        sys.exit(f"Source excerpt changed: {name}")


extract("bones", (1, len(sources["bones"])))
extract("math3", (6, 26), (158, 200))
extract("skin_glb", (6, 228))
extract("skin", (8, 8), (259, 280))
extract("transform3d", (3, 17), (64, 72), (108, 143))
extract("mesh3d", (3, 3), (28, 37), (202, 206))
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
if "".join(sources["gltf3d"][165:179]) not in scene:
    sys.exit("Source excerpt changed: embedded image validation")
if "".join(sources["gltf3d"][623:629]) not in scene:
    sys.exit("Source excerpt changed: external glTF buffer matching")
if "".join(sources["gltf3d"][398:412]) not in (here / "sparse.blood").read_text():
    sys.exit("Source excerpt changed: normal reconstruction after sparse positions")
