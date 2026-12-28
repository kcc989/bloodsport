"""Stage the four openly licensed gallery GLBs from a fixed Khronos revision."""
import argparse
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

root = Path(__file__).resolve().parents[2]
revision = "6927e3f720516e33929f0361d564a2c075f4b3d2"
base = f"https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/{revision}/Models"
names = ("CesiumMan", "Fox", "AnimatedMorphCube", "MorphPrimitivesTest")
checks = {}
for path in ("examples/assets/rigs/samples.sha256", "examples/animation/morph/samples.sha256"):
    for row in (root / path).read_text().splitlines():
        digest, name = row.split()
        checks[name] = digest

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=root / "target/assets")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    args.directory.mkdir(exist_ok=True, parents=True)
    for name in names:
        target = args.directory / f"{name}.glb"
        present = target.exists()
        if present or args.offline:
            data = target.read_bytes()
        else:
            with urlopen(f"{base}/{name}/glTF-Binary/{target.name}", timeout=45) as src:
                data = src.read(8 << 20)
        if sha256(data).hexdigest() != checks[target.name]:
            raise SystemExit(f"Checksum mismatch for {target.name}")
        if not present:
            with target.open("xb") as out:
                out.write(data)
        print(target.name, checks[target.name])
