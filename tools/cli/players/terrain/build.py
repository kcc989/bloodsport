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
READY = ROOT / "backends/physics-rapier/target/web"
WEB.mkdir(parents=True, exist_ok=True)

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "workspace.blood").write_text('Workspace { members: ["app", "physics"] }\n')
    lib = root / "physics"
    (lib / "native").mkdir(parents=True)
    for file in (ROOT / "packages/physics").glob("*.blood"):
        shutil.copy(file, lib)
    shutil.copy(ROOT / "packages/physics/native/libbloodsport_rapier.a", lib / "native")
    app = root / "app"
    app.mkdir()
    shutil.copy(DEMO / "sandbox.blood", app)
    shutil.copy(HERE / "read.blood.in", app / "read.blood")
    for output, flags, link in [(OUT / "drop.so", [], ""),
                                (WEB / "drop.wasm", ["--target", "wasm32-unknown-unknown"],
                                 'common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }')]:
        (app / "package.blood").write_text('''Package {
    name: "drop_demo"
    deps: [Dep { name: "physics", allow_ffi: true }]
    ffi: Ffi {
        ''' + link + '''
        symbols: ["sandbox_open", "sandbox_control", "sandbox_lines", "sandbox_joint", "sandbox_loads", "terrain_read"]
    }
}
''')
        subprocess.run(["blood", "check"], cwd=root, check=True)
        subprocess.run(["blood", "build", "drop_demo", *flags, "--emit", "cdylib", "-o", output],
                       cwd=root, check=True)

for asset in ["terrain.bpsc", "solver.wasm"]:
    shutil.copy(READY / asset, WEB)
page = (DEMO / "sandbox.html").read_text()
anchor = "await choose();"
if page.count(anchor) != 1 or page.count('value="terrain"') != 1:
    raise ValueError("review sandbox registration against the current UI")
page = page.replace('value="terrain"', 'value="terrain" selected')
reader = (HERE / "read.js").read_text()
(WEB / "sandbox.html").write_text(page.replace(anchor, anchor + "\n" + reader))
