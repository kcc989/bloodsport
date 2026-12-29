"""Check alternate browser application manifests without a GPU."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
# Match the source packages staged by the browser builds.
members = ["packages/gfx", "packages/input", "packages/physics",
           "packages/assets", "packages/animation", "backends/bloodshot-core",
           "examples/physics", "examples/glider", "examples/interactive-platform", "examples/relay",
           "packages/math", "packages/bbox3d", "examples/topple", "examples/volley", "examples/volley/web", "packages/nav", "packages/bnav"]
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    for member in members:
        source = root / member
        target = stage / member
        if member in ("backends/bloodshot-core", "packages/bbox3d", "packages/bnav"):
            shutil.copytree(source, target)
            continue
        target.mkdir(parents=True)
        if member == "examples/relay":
            for name in ("main.blood", "main_exports.blood"):
                shutil.copyfile(root / "examples/rig-view" / name, target / name)
        for path in source.glob("*.blood"):
            if path.name != "package.blood":
                shutil.copyfile(path, target / path.name)
        # Physics tests have the same manifest for native and web.
        manifest = "package.web" if (source / "package.web").exists() else "package.blood"
        shutil.copyfile(source / manifest, target / "package.blood")
    (stage / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(members) + ' }\n')
    subprocess.run(["blood", "check"], cwd=stage, check=True)
    # Blood checks the export allowlist during emission. Relay imports the
    # rig-view sources, whose exported surface can grow independently.
    subprocess.run(["blood", "build", "rig_view", "--target", "wasm32-unknown-unknown",
                    "--emit", "cdylib", "-o", "mission.wasm"], cwd=stage, check=True)
    subprocess.run(["blood", "build", "topple", "--target", "wasm32-unknown-unknown",
                    "--emit", "cdylib", "-o", "topple.wasm"], cwd=stage, check=True)
    subprocess.run(["blood", "build", "volley_web", "--target", "wasm32-unknown-unknown",
                    "--emit", "cdylib", "-o", "volley.wasm"], cwd=stage, check=True)
