"""Cook a selected GLB skin offline into a new directory using Blood 0.0.25."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zlib

root = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--node", type=int, required=True)
    parser.add_argument("--part", type=int, default=0)
    parser.add_argument("--clip", type=int, help="animation index, omit for the rest pose")
    parser.add_argument("--texture", type=Path, help="optional caller-selected PNG or JPEG base color")
    parser.add_argument("--filter", choices=("nearest", "linear"), help="atlas sampler (default nearest)")
    parser.add_argument("--reuse", type=Path, help="trusted previous output to check for current skin and texture")
    parser.add_argument("--zlib", action="store_true", help="also emit standard zlib streams for mesh and clip")
    args = parser.parse_args()
    if args.filter and not args.texture:
        parser.error("--filter requires --texture")
    for index in (args.node, args.part, args.clip):
        if index is not None and not 0 <= index <= 0xffffffff:
            parser.error("Selection indices must be unsigned 32-bit integers")
    if args.output.exists():
        parser.error("Output directory already exists")
    blood = os.environ.get("BLOOD") or shutil.which("blood") or root / ".tools/blood/blood"
    executable = Path(blood).resolve()
    subprocess.run([sys.executable, root / "backends/bloodshot-core/verify.py"], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for name in ("backends/bloodshot-core", "packages/assets", "examples/assets/cooker"):
            shutil.copytree(root / name, stage / Path(name).name, ignore=shutil.ignore_patterns(".*"))
        (stage / "workspace.blood").write_text(
            'Workspace {toolchain:"0.0.25", members:["bloodshot-core","assets","cooker"]}')
        (stage / "cooker/package.blood").write_text(
            'Package {name:"cooker", entry:"cooker.main", caps:[.Fs,.Stdio], '
            'deps:[Dep {name:"assets"}, Dep {name:"bloodshot"}]}')
        shutil.copyfile(args.source, stage / "input.glb")
        (stage / "request.json").write_text(json.dumps(
            dict(node=args.node, part=args.part, clip=args.clip)))
        if args.reuse:
            # Snapshot regular files in the isolated workspace. Only the native
            # typed validator can authorize reuse. Missing files are a miss.
            for name, maximum in (("mesh.bmas", 1 << 30), ("clip.bmas", 1 << 30),
                                  ("manifest.json", 4096)):
                path = args.reuse / name
                if path.is_file() and 0 < path.stat().st_size <= maximum:
                    shutil.copyfile(path, stage / name)
        for command in ([executable, "check"], [executable, "build", "cooker.main", "-o", "cook"],
                        [stage / "cook"]):
            subprocess.run(command, cwd=stage, check=True)
        if args.texture:
            command = [sys.executable, stage / "assets/cook_texture.py", args.texture,
                       stage / "base-color"]
            if args.reuse:
                command += ["--reuse", args.reuse]
            subprocess.run(command, check=True)
        records = ["mesh.bmas", "clip.bmas", "manifest.json"]
        if args.zlib:
            for name in ("mesh.bmas", "clip.bmas"):
                if (stage / name).stat().st_size > 256 << 20:
                    parser.error("Compressed path supports at most 256 MiB per raw record")
                encoder = zlib.compressobj(6)
                with (stage / name).open("rb") as source, (stage / (name+".zlib")).open("wb") as out:
                    while chunk := source.read(65536):
                        out.write(encoder.compress(chunk))
                    out.write(encoder.flush())
                records.append(name+".zlib")
        args.output.mkdir()
        if args.texture:
            color = stage / "base-color"
            mesh = json.loads((stage / "manifest.json").read_bytes())
            texture = json.loads((color / "manifest.json").read_bytes())
            material = dict(schema=1, filter=args.filter or "nearest",
                            mesh_sha256=mesh["mesh_sha256"], texture_sha256=texture["artifact_sha256"])
            (args.output / "material.json").write_text(json.dumps(material, sort_keys=True)+"\n")
            shutil.copyfile(color / "texture.bmas", args.output / "texture.bmas")
            shutil.copyfile(color / "manifest.json", args.output / "texture-manifest.json")
        for name in records:
            shutil.copyfile(stage / name, args.output / name)


if __name__ == "__main__":
    main()
