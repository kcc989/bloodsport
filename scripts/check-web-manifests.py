"""Check alternate browser application manifests without loading Rust or a GPU."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
# Match the source packages staged by the physics and interactive browser builds.
members = ["packages/gfx", "packages/input", "packages/physics",
           "examples/physics", "examples/interactive-platform"]
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    for member in members:
        source = root / member
        target = stage / member
        target.mkdir(parents=True)
        for path in source.glob("*.blood"):
            if path.name != "package.blood":
                shutil.copyfile(path, target / path.name)
        manifest = "package.web" if member.startswith("examples/") else "package.blood"
        shutil.copyfile(source / manifest, target / "package.blood")
    (stage / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(members) + ' }\n')
    raise SystemExit(subprocess.run(["blood", "check"], cwd=stage).returncode)
