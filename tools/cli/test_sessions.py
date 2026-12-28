"""End-to-end projects, replay and negative session/fuzz fixtures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

import sys

sys.dont_write_bytecode = True
import sessions

CLI = Path(__file__).resolve().with_name("bloodsport")


class Sessions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.config = json.loads(self.call("new", "queue", "--template", "observable"))

    def call(self, *args, ok=True):
        p = subprocess.run([CLI, *args], cwd=self.folder, text=True, capture_output=True)
        self.assertEqual(p.returncode, 0 if ok else 1, p.stderr)
        return p.stdout

    def test_reload(self):
        content = self.folder / "queue/content.json"
        document = json.loads(content.read_text())
        with subprocess.Popen([CLI, "session", "--project", "queue", "--content", content,
                               "--record", "trace"], cwd=self.folder, text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            def send(delays):
                print(json.dumps(dict(delays=delays)), file=proc.stdin, flush=True)
                return json.loads(proc.stdout.readline())
            try:
                self.assertEqual(send([3])["result"]["tick"], 0)
                content.write_text("{")
                self.assertFalse(send([])["accepted"])
                content.write_text(json.dumps(dict(document, snapshot="wrong")))
                self.assertFalse(send([])["accepted"])
                document["fields"]["advance"] = 1000001
                content.write_text(json.dumps(document))
                self.assertFalse(send([])["accepted"])
                document["fields"]["advance"] = 2
                content.write_text(json.dumps(document))
                result = send([])["result"]
                self.assertEqual(result["tick"], 1)
                self.assertEqual(result["streams"][1]["value"], [3])
            finally:
                proc.stdin.close()
            self.assertEqual(proc.wait(timeout=10), 1)
        content.unlink()
        self.assertIn("verified 2 ticks", self.call("replay", "trace", "--project", "queue"))
        self.assertIn("verified 1 ticks", self.call("replay", "trace", "--project", "queue",
                                                   "--from-tick", "1"))

    def test_runtime_schema(self):
        args = [CLI, "session", "--project", "queue", "--content", "queue/content.json",
                "--record", "trace"]
        source = self.folder / "queue/app/main.blood"
        original = source.read_text()
        source.write_text(original.replace("dispatch.v1", "dispatch.v2"))
        def run():
            return subprocess.run(args, input='{"delays":[]}\n', cwd=self.folder,
                                  text=True, capture_output=True)
        rejected = run()
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("incompatible", json.loads(rejected.stdout)["error"])
        self.assertFalse((self.folder / "trace").exists())
        source.write_text(original)
        accepted = run()
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertTrue(json.loads(accepted.stdout)["accepted"])
        self.assertTrue((self.folder / "trace").exists())

    def test_seeds(self):
        args = ["fuzz", "--project", "queue", "--cases", "2", "--steps", "8", "--seed"]
        digest = json.loads(self.call(*args, "12"))["inputs_sha256"]
        self.assertEqual(json.loads(self.call(*args, "12"))["inputs_sha256"], digest)
        self.assertNotEqual(json.loads(self.call(*args, "13"))["inputs_sha256"], digest)
        self.call(*args, "-1", ok=False)
        self.call(*args, "0", "--steps", "513", ok=False)
        self.config["fuzz"]["corpus"] = [dict(advance=0, delays=[])]
        (self.folder / "queue/bloodsport.json").write_text(json.dumps(self.config))
        report = json.loads(self.call(*args, "12", "--on-failure", "failure", ok=False))
        self.assertEqual(report["failure"], dict(kind="stalled", stream="queue.interval", tick=4))
        self.assertEqual(json.loads((self.folder / "failure/report.json").read_text()), report)
        self.assertIn("verified 8 ticks", self.call("replay", "failure/trace.json", "--project", "queue"))

    def test_abnormal_adapter(self):
        app = self.folder / "fixture"
        args = SimpleNamespace(seed=1, steps=8, cases=1, project=self.folder, timeout_ms=500,
                               on_failure=None)
        for body, kind in [("kill -TERM $$", "crash"), ("exit 42", "exit"),
                           ("exec sleep 3", "timeout"), ("echo invalid", "protocol")]:
            with self.subTest(kind=kind):
                app.write_text("#!/bin/sh\n" + body + "\n")
                app.chmod(0o700)
                out = io.StringIO()
                with redirect_stdout(out), self.assertRaises(SystemExit):
                    sessions.fuzz(args, self.config, app)
                self.assertEqual(json.loads(out.getvalue())["failure"]["kind"], kind)


if __name__ == "__main__":
    unittest.main()
