"""Compile the existing sandbox exports and an opt-in observation in isolation."""
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = ROOT / "target/terrain-probe"
WEB = OUT / "web"
DEMO = ROOT / "examples/physics"
READY = ROOT / "target/physics/web"
WEB.mkdir(parents=True, exist_ok=True)

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "workspace.blood").write_text('Workspace { members: ["app", "bbox3d", "physics"] }\n')
    lib = root / "physics"
    lib.mkdir()
    shutil.copytree(ROOT / "packages/bbox3d", root / "bbox3d")
    for file in (ROOT / "packages/physics").glob("*.blood"):
        shutil.copy(file, lib)
    app = root / "app"
    app.mkdir()
    shutil.copy(DEMO / "sandbox.blood", app)
    shutil.copy(HERE / "read.blood.in", app / "read.blood")
    (app / "package.blood").write_text('''Package {
    name: "drop_demo"
    caps: [.Scheduler]
    deps: [Dep { name: "physics", caps: [.Scheduler] }]
    ffi: Ffi {
        symbols: ["sandbox_open", "sandbox_control", "sandbox_lines", "sandbox_joint", "sandbox_loads", "terrain_read"]
    }
}
''')
    subprocess.run(["blood", "check"], cwd=root, check=True)
    for output, flags in [(OUT / "drop.so", []), (WEB / "drop.wasm", ["--target", "wasm32-unknown-unknown"])]:
        subprocess.run(["blood", "build", "drop_demo", *flags, "--emit", "cdylib", "-o", output],
                       cwd=root, check=True)

shutil.copy(READY / "terrain.bpsc", WEB)
page = (DEMO / "sandbox.html").read_text()
anchor = "await choose();"
if page.count(anchor) != 1 or page.count('value="terrain"') != 1:
    raise ValueError("review sandbox registration against the current UI")
page = page.replace('value="terrain"', 'value="terrain" selected')
reader = (HERE / "read.js").read_text()
(WEB / "sandbox.html").write_text(page.replace(anchor, anchor + "\n" + reader))
