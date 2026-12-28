"""Build an external Blood workspace and run the conveyor against stdin frames."""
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
    for name in ("clock", "world"):
        (root / name).mkdir()
        for source in (ROOT / "extras" / name).glob("*.blood"):
            shutil.copyfile(source, root / name / source.name)
    app = root / "app"
    app.mkdir()
    shutil.copyfile(HERE / "main.blood.in", app / "main.blood")
    (app / "package.blood").write_text('''Package {
        name: "conveyor"
        entry: "conveyor.main"
        caps: [.Stdio]
        deps: [Dep { name: "bs_world" }, Dep { name: "bs_clock" }]
    }
    ''')
    (root / "workspace.blood").write_text('Workspace { members: ["app", "clock", "world"] }\n')
    for args in (["check"], ["test"], ["build", "conveyor.main", "-o", "line"]):
        subprocess.run(["blood", *args], cwd=root, check=True, stdout=sys.stderr)

    def run(times):
        data = subprocess.check_output([root / "line"], input=json.dumps(times), cwd=root, text=True)
        return [json.loads(row) for row in data.splitlines()]
    rows = run([16, 17, 1, 33, 100])
    assert [r["tick"] for r in rows] == [0, 1, 2, 4, 8]
    assert [r["delivered"] for r in rows] == [[], [], [2], [1, 4], [6, 7, 5]]
    assert rows[-1]["dropped"] == 2
    assert run([67])[0]["delivered"] == [2, 1, 4]
    assert run([1] * 1000)[-1]["tick"] == 60
    subprocess.run([root / "line"], cwd=root, check=True)
