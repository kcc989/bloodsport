"""Cook a selected GLB skin offline into a new directory using Blood 0.0.25."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--node", type=int, required=True)
    parser.add_argument("--part", type=int, default=0)
    parser.add_argument("--clip", type=int, help="animation index, omit for the rest pose")
    args = parser.parse_args()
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
        for command in ([executable, "check"], [executable, "build", "cooker.main", "-o", "cook"],
                        [stage / "cook"]):
            subprocess.run(command, cwd=stage, check=True)
        args.output.mkdir()
        for name in ("mesh.bmas", "clip.bmas", "manifest.json"):
            shutil.copyfile(stage / name, args.output / name)


if __name__ == "__main__":
    main()
