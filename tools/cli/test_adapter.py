"""Native snapshot replay through built-in and caller-registered entry points."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().with_name("bloodsport")
ROOT = CLI.parents[2]


class Adapter(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def invoke(self, *args, success=True):
        proc = subprocess.run([CLI, *args], cwd=self.tmp, text=True, capture_output=True)
        self.assertEqual(proc.returncode == 0, success, proc.stderr)
        return proc.stdout if success else proc.stderr

    def test_live_delivery_before_exit(self):
        # A producer that cannot complete until its first observation was received.
        executable = self.tmp / "producer"
        executable.write_text("""#!/usr/bin/env python3
import json, time
from pathlib import Path
h = dict(lo=0, hi=0)
print(json.dumps(h), flush=True)
row = dict(checkpoint=dict(tick=0, input_hash=h, state_hash=h),
           snapshot=dict(schema="demo", payload="{}"),
           streams=[dict(tick=0, stream="ready", kind="event", payload="true")])
print(json.dumps(row), flush=True)
for i in range(200):
    if Path("seen").exists():
        break
    time.sleep(.02)
else:
    raise SystemExit(1)
""")
        executable.chmod(0o700)
        (self.tmp / "input").write_text("[0]")
        with subprocess.Popen([CLI, "run", "--example", "gate", "--inputs", "input",
                               "--adapter", executable, "--live", "ready"],
                              cwd=self.tmp, stdout=subprocess.PIPE, text=True) as process:
            self.assertTrue(json.loads(process.stdout.readline())["value"])
            self.assertIsNone(process.poll())
            (self.tmp / "seen").touch()
            self.assertEqual(process.wait(timeout=5), 0)

    def test_live_blood(self):
        live = self.invoke("run", "--example", "dispatch", "--live", "queue.pending",
                           "--record", "trace")
        recorded = self.invoke("inspect", "trace", "--stream", "queue.pending")
        self.assertEqual(live, recorded)
        self.assertEqual([json.loads(line)["value"] for line in live.splitlines()], [2, 1, 2, 0])
        self.assertIn("no observations", self.invoke("run", "--example", "dispatch", "--live",
                                                    "private", success=False))

    def test_restore(self):
        trace = self.tmp / "dispatch.json"
        self.invoke("run", "--example", "dispatch", "--record", trace)
        self.assertIn("verified 4 ticks", self.invoke("replay", trace))
        self.assertIn("verified 3 ticks starting at 1", self.invoke("replay", trace, "--from-tick", "1"))
        self.assertEqual(json.loads(self.invoke("inspect", trace, "--list")),
                         ["queue.interval", "queue.pending", "queue.released"])
        event = self.invoke("inspect", trace, "--stream", "queue.released", "--ticks", "3:3")
        self.assertEqual(json.loads(event)["value"], [12, 10])
        snapshot = json.loads(self.invoke("inspect", trace, "--snapshot", "0"))
        self.assertEqual(json.loads(snapshot["payload"]), {"now": 1, "deadlines": [2, 12]})
        recording = json.loads(trace.read_text())
        recording["ticks"][0]["snapshot"]["payload"] = '{"now":1,"deadlines":[2,9]}'
        trace.write_text(json.dumps(recording))
        self.assertIn("restored state hash mismatch",
                      self.invoke("replay", trace, "--from-tick", "1", success=False))
        self.assertIn("no resume checkpoint", self.invoke("replay", trace, "--from-tick", "-1",
                                                         success=False))

    def test_external(self):
        # Build independently. The CLI never sees this app's sources or path in a trace.
        members = ["extras/replay", "tools/inspector", "tools/cli/dispatch"]
        for member in members:
            shutil.copytree(ROOT / member, self.tmp / member,
                            ignore=shutil.ignore_patterns(".blood", ".cache"))
        (self.tmp / "workspace.blood").write_text("Workspace { members: " + json.dumps(members) + " }")
        subprocess.run(["blood", "build", "bs_dispatch.main", "-o", "queue"], cwd=self.tmp, check=True)
        (self.tmp / "input").write_text('[{"advance":2,"delays":[5]},{"advance":3,"delays":[]}]')
        self.invoke("run", "--example", "custom-queue", "--inputs", "input", "--adapter", "./queue",
                    "--record", "trace")
        self.assertIn("explicit --adapter", self.invoke("replay", "trace", success=False))
        self.assertIn("verified 1 ticks", self.invoke("replay", "trace", "--from-tick", "1",
                                                     "--adapter", "./queue"))
        trace = json.loads((self.tmp / "trace").read_text())
        self.assertEqual(trace["ticks"][1]["streams"][1]["value"], [5])
        trace["ticks"][1]["streams"][1]["value"] = [6]
        (self.tmp / "trace").write_text(json.dumps(trace))
        self.assertIn("streams mismatch at tick 1", self.invoke("replay", "trace",
                                                               "--adapter", "./queue", success=False))


if __name__ == "__main__":
    unittest.main()
