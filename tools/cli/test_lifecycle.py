"""External fault injection through the public CLI. Linux, Blood and Playwright Chromium."""
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")
PRIVATE = "private-data-must-not-escape"
HEADER = """
import os, signal, subprocess, sys, time, json
h = {"lo":0,"hi":1}
print(json.dumps(h))
private = "private-data-must-not-escape"
row = dict(checkpoint=dict(input_hash=h,state_hash=h,tick=0),
           snapshot=dict(schema="fixture",payload="{}"),
           streams=[dict(stream="ready",kind="event",tick=0,payload=json.dumps(private))])
print(json.dumps(row), flush=True)
print(private, file=sys.stderr, flush=True)
"""


class Lifecycle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="fault lab ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.serial = 0

    def run_cli(self, *args, reason="ok", last=0, status=1):
        self.serial += 1
        path = self.root / f"diagnostic-{self.serial}.json"
        run = subprocess.run([CLI, "--diagnostics", path, *args], capture_output=True, text=True,
                             cwd=self.root, timeout=40)
        self.assertEqual(run.returncode, 0 if reason == "ok" else status, run.stderr)
        self.assertNotIn(PRIVATE, path.read_text() + run.stdout + run.stderr)
        result = json.loads(path.read_text())
        self.assertEqual(result["code"], reason, result)
        if reason != "ok":
            self.assertEqual(result["details"]["last_confirmed_tick"], last, result)
            self.assertEqual(result["recovery"][0][0], str(CLI))
            self.assertFalse((self.root / "partial").exists())
        return result

    def test_native(self):
        adapter = self.root / "fixture"
        inputs = self.root / "inputs"
        inputs.write_text("[0,1]")
        command = ("run", "--example", "independent", "--adapter", adapter, "--inputs", inputs,
                   "--timeout-ms", "600", "--record", "partial")

        def fault(body, code):
            adapter.write_text("#!" + sys.executable + "\n" + HEADER + body)
            adapter.chmod(0o700)
            return self.run_cli(*command, reason=code)

        # Not os.abort(): macOS shows the user a crash notification for it.
        crash = fault("os.kill(os.getpid(), signal.SIGKILL)", "application_crash")
        self.assertEqual(crash["details"]["signal"], signal.SIGKILL)
        self.run_cli(*crash["recovery"][0][1:], reason="application_crash")
        exit_case = fault("sys.exit(19)", "application_exit")
        self.assertEqual(exit_case["details"]["exit_code"], 19)
        fault("print(private, flush=True); time.sleep(5)", "malformed_stream")
        fault("os.close(1); os.close(2); time.sleep(5)", "application_timeout")
        over = fault("sys.stderr.write('X'*(2<<20))", "output_limit")
        self.assertEqual(over["details"]["channel"], "stderr")
        over = fault("sys.stdout.write('X'*(17<<20))", "output_limit")
        self.assertEqual(over["details"]["channel"], "line")
        # A helper inheriting the session must stop. A separate sibling remains live.
        helper = "from pathlib import Path; import time; Path('started').touch(); time.sleep(1); Path('escaped').touch()"
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"]) as sibling:
            try:
                fault(f"subprocess.Popen([sys.executable, '-c', {helper!r}])\nwhile True: pass", "application_timeout")
                self.assertTrue((self.root / "started").exists())
                time.sleep(.8)
                self.assertFalse((self.root / "escaped").exists())
                self.assertIsNone(sibling.poll())
            finally:
                sibling.terminate()

    def test_blood(self):
        self.run_cli("new", "project", "--template", "observable")
        source = self.root / "project/app/main.blood"
        original = source.read_text()
        source.write_text(original.replace("let command =", "while tick == 1 {}\n        let command ="))
        result = self.run_cli("run", "--project", "project", "--isolated", "--record", "partial",
                              "--timeout-ms", "500", reason="application_timeout")
        source.write_text(original)
        self.run_cli(*result["recovery"][0][1:])

    def test_native_library(self):
        self.run_cli("new", "app", "--template", "graphics")
        registration = self.root / "app/bloodsport.json"
        app = json.loads(registration.read_bytes())
        app["audit"]["inputs"] = dict(left=dict(steps=1, move=[100, 180]), right=dict(steps=1, move=[510, 120]))
        registration.write_text(json.dumps(app))
        source = self.root / "app/app/lib.blood"
        original = source.read_text()
        source.write_text(original.replace("let r =", "while x > 400.0 {}\n    let r ="))
        result = self.run_cli("audit", "--project", "app", "--seed", "3", "--steps", "3", "--output",
                              "partial", "--timeout-ms", "900", reason="application_timeout", last=1, status=2)
        source.write_text(original)
        self.run_cli(*result["recovery"][0][1:])

    def test_browser(self):
        self.run_cli("new", "app", "--template", "graphics")
        source = self.root / "app/web/controls.js"
        original = source.read_text()
        for body, code in [(f'throw Error("{PRIVATE}");', "browser_error"),
                           ("return {frame:2};", "malformed_stream"),
                           ("while(true) {}", "application_timeout")]:
            source.write_text(original.replace("step(command) {", "step(command) { if (frames === 1) {" + body + "}"))
            result = self.run_cli("audit", "--project", "app", "--backend", "web", "--steps", "3",
                                  "--output", "partial", "--timeout-ms", "4000", reason=code, status=2)
        source.write_text(original)
        self.run_cli(*result["recovery"][0][1:])


if __name__ == "__main__":
    unittest.main()
