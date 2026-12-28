"""Compile a consumer with exactly its portable and native dependency closure."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
members = ["examples/courier", "backends/headless", "backends/bloodshot-core",
           "packages/input", "packages/platform", "packages/animation",
           "packages/nav", "packages/gfx"]
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    for member in members:
        for source in (root / member).rglob("*.blood"):
            relative = source.relative_to(root)
            if any(part.startswith(".") for part in relative.parts):
                continue
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    shutil.copytree(root / "packages/nav/lib", stage / "packages/nav/lib")
    (stage / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(members) + ' }\n')
    subprocess.run(["blood", "check"], cwd=stage, check=True)
    subprocess.run(["blood", "run", "courier.main"], cwd=stage, check=True)

# Resolve every public package without examples, tools, or optional extras.
# Blood checks declared grants and dependencies using its own manifest parser.
core = sorted(p.parent.relative_to(root).as_posix()
              for p in (root / "packages").glob("*/package.blood"))
core += ["backends/bloodshot-core", "vendor/blood/pkg/audio"]
with tempfile.TemporaryDirectory() as core_dir:
    for member in core:
        shutil.copytree(root / member, Path(core_dir) / member,
                        ignore=shutil.ignore_patterns(".build", ".blood", "native", "lib"))
    (Path(core_dir) / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(core) + ' }\n')
    subprocess.run(["blood", "check"], cwd=core_dir, check=True)
