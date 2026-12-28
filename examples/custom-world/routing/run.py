"""Build and test a Blood decision consumer with just bs_action, then read stdin."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "action").mkdir()
    for source in (HERE.parents[2] / "extras/action").glob("*.blood"):
        shutil.copyfile(source, root / "action" / source.name)
    app = root / "app"
    app.mkdir()
    shutil.copyfile(HERE / "main.blood.in", app / "main.blood")
    shutil.copyfile(HERE / "policy.blood.in", app / "policy.blood")
    (app / "package.blood").write_text('''Package {
        name: "routing"
        entry: "routing.main"
        caps: [.Stdio]
        deps: [Dep { name: "bs_action" }]
    }
    ''')
    (root / "workspace.blood").write_text('Workspace { members: ["app", "action"] }\n')
    for args in (["check"], ["test"], ["build", "routing.main", "-o", "router"]):
        subprocess.run(["blood", *args], cwd=root, check=True, stdout=sys.stderr)

    a = dict(station=7, tick=10, free=1, delay=9)
    b = dict(station=8, tick=10, free=2, delay=14)
    excluded = [dict(a, station=1, free=0, delay=0), dict(a, station=2, tick=100, delay=0)]
    inputs = [dict(now=10, readings=[a, b, *excluded]), dict(now=12, readings=[b, a, *excluded]),
              dict(now=13, readings=[a, b]), dict(now=14, readings=[]),
              dict(now=15, readings=[dict(b, tick=15, delay=7)])]
    raw = subprocess.check_output([root / "router"], input=json.dumps(inputs), text=True, cwd=root)
    rows = [json.loads(line) for line in raw.splitlines()]
    assert [row["station"] for row in rows] == [7, 7, None, None, 8], rows
    assert [row["score"] for row in rows] == [-4, -4, None, None, 3]
    assert [row["changed_mode"] for row in rows] == [True, False, True, False, True]
    subprocess.run([root / "router"], cwd=root, check=True)
