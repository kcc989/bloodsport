"""Build a fresh independent lamp workspace and verify both subscribers."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for folder in ("extras/clock", "extras/action", "packages/input"):
        package = root / Path(folder).name
        package.mkdir()
        for source in (ROOT / folder).glob("*.blood"):
            shutil.copyfile(source, package / source.name)
    app = root / "app"
    app.mkdir()
    shutil.copyfile(HERE / "main.blood.in", app / "main.blood")
    (app / "package.blood").write_text('''Package {
        name: "lamp"
        entry: "lamp.main"
        caps: [.Stdio]
        deps: [Dep { name: "bs_action" }, Dep { name: "bs_clock" }, Dep { name: "input" }]
    }
    ''')
    (root / "workspace.blood").write_text('Workspace { members: ["app", "clock", "action", "input"] }\n')
    for args in (["check"], ["test"], ["build", "lamp.main", "-o", "demo"]):
        subprocess.run(["blood", *args], cwd=root, check=True, stdout=sys.stderr)

    def run(inputs):
        data = subprocess.check_output([root / "demo"], input=json.dumps(inputs), cwd=root, text=True)
        return [json.loads(row) for row in data.splitlines()]

    rows = run([1, 0, 1, 0, 1, 1, 2, 0])
    assert [r["changes"] for r in rows] == [1, 2, 3, 4, 5, 5, 6, 6]
    assert rows[3]["missed"] == 2 and rows[7]["missed"] == 0
    assert rows[3]["audit"] == [dict(tick=2, lit=True), dict(tick=3, lit=False)]
    assert rows[7]["audit"] == [dict(tick=4, lit=True), dict(tick=6, lit=False)]
    assert [r["lit"] for r in run([3, 4, 1, 5, 0])] == [False, True, True, True, False]
    subprocess.run([root / "demo"], cwd=root, check=True)
