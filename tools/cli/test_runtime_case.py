"""Opt-in Linux/Chromium reducer exercise with independent workspaces."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import audit
import parity
import runtime_case

CLI = Path(__file__).resolve().with_name("bloodsport")


class Cases(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory(prefix="runtime search ")
        self.addCleanup(stage.cleanup)
        self.root = Path(stage.name)
        self.index = 0

    def call(self, *args, status=0, code="ok"):
        self.index += 1
        sidecar = self.root / f"result{self.index}.json"
        run = subprocess.run([CLI, "--diagnostics", sidecar, *args], capture_output=True,
                             text=True, cwd=self.root, timeout=120)
        self.assertEqual(run.returncode, status, run.stderr)
        report = json.loads(sidecar.read_bytes())
        self.assertEqual(report["code"], code, report)
        return json.loads(run.stdout) if run.stdout else None, report

    def test_external(self):
        config, _ = self.call("new", "demo", "--template", "observable")
        config["audit"] = dict(protocol=audit.FORMAT, inputs=dict(
            arm=dict(advance=0, delays=[1]), idle=dict(advance=0, delays=[]), go=dict(advance=1, delays=[])),
            invariants=dict(capacity=dict(stream="queue.pending", within=[0, 8])))
        registration = self.root / "demo/bloodsport.json"
        registration.write_text(json.dumps(config))
        source = self.root / "demo/app/main.blood"
        original = source.read_text()
        source.write_text(original.replace("let start = queue.now",
            "if queue.deadlines.len() == 1 && command.advance == 1 { assert false }\n        let start = queue.now"))
        base = ("audit", "--runtime", "--project", "demo")
        seed = (*base, "--seed", "2", "--steps", "7")
        failure = dict(status=1, code="runtime_reproduced")
        full, diag = self.call(*seed, "--budget", "24", "--output", "full", **failure)
        self.assertEqual(full["indices"], [2, 4])
        self.assertTrue(full["minimal_in_prefix"])
        self.assertEqual(full["trials"][-1]["detail"], 101)
        self.assertEqual(len(full["trials"]), full["attempts"] + 4)
        limited, _ = self.call(*seed, "--budget", "1", "--output", "limited", **failure)
        self.assertEqual(limited["indices"], [0, 1, 2, 3, 4])
        self.assertFalse(limited["minimal_in_prefix"])
        path = self.root / "full/failure.json"
        for private in ("delays", "queue.pending", "advance", "snapshot", "state_hash", str(self.root)):
            self.assertNotIn(private, path.read_text())
        replay, recheck = diag["recovery"]
        repeated, _ = self.call(*replay[1:], **failure)
        self.assertEqual(repeated["inputs"], ["arm", "go"])
        bad = (*base, "--output", "bad")
        self.call(*bad, "--retries", "4", status=2, code="invalid_request")
        saved = json.loads(path.read_bytes())
        for key, value in (("indices", [2, 2]), ("inputs", ["go", "arm"]), ("retries", True),
                           ("timeout_ms", 20001), ("extra", "ignore")):
            case = dict(saved["case"], **{key: value})
            (self.root / "tampered").write_text(json.dumps(dict(case=case, sha256=parity.sha(case))))
            self.call(*bad, "--replay", "tampered", status=2, code="invalid_request")
        altered = saved["case"]
        altered["result"]["detail"] = 102
        (self.root / "tampered").write_text(json.dumps(dict(case=altered, sha256=parity.sha(altered))))
        drift, _ = self.call(*base, "--output", "changed", "--replay", "tampered",
                             status=2, code="runtime_diverged")
        self.assertFalse((self.root / "changed/failure.json").exists())
        self.assertFalse(drift["minimal_in_prefix"])
        source.write_text(original)
        self.call(*bad, "--replay", path, status=2, code="invalid_request")
        self.assertFalse((self.root / "bad").exists())
        fixed, _ = self.call(*recheck[1:])
        self.assertEqual(fixed["status"], "passed")
        self.assertTrue(all(r["reason"] == "passed" for r in fixed["trials"]))

    def test_browser(self):
        config, _ = self.call("new", "app", "--template", "graphics")
        config["audit"]["inputs"] = dict(left=dict(steps=1, move=[110, 120]), right=dict(steps=1, move=[510, 210]))
        (self.root / "app/bloodsport.json").write_text(json.dumps(config))
        controls = self.root / "app/web/controls.js"
        original = controls.read_text()
        controls.write_text(original.replace("step(command) {",
            'step(command) { if (frames && command.move[0] > 400) throw Error("private-js-value");'))
        proof, diag = self.call("audit", "--runtime", "--project", "app", "--backend", "web",
                               "--seed", "3", "--steps", "4", "--budget", "7", "--timeout-ms", "5000",
                               "--output", "out", status=1, code="runtime_reproduced")
        self.assertEqual(proof["indices"], [0, 2])
        self.assertTrue(proof["minimal_in_prefix"])
        self.assertEqual(proof["trials"][0]["reason"], "browser_error")
        for path in (self.root / "out").iterdir():
            self.assertNotIn("private-js-value", path.read_text())
        replay, recheck = diag["recovery"]
        self.call(*replay[1:], status=1, code="runtime_reproduced")
        controls.write_text(original)
        self.call(*recheck[1:])

    def test_signature(self):
        record = dict(reason="application_crash", detail=6, frames=["previous", "now"])
        key = runtime_case.signature(record, [0, 1, 2])
        for change in [dict(reason="application_exit"), dict(detail=9), dict(frames=["previous", "different"])]:
            self.assertNotEqual(key, runtime_case.signature(dict(record, **change), [0, 1, 2]))
        self.assertNotEqual(key, runtime_case.signature(record, [0, 1, 3]))
        self.assertEqual(key, runtime_case.signature(dict(record, frames=["now"]), [1, 2]))

    def test_supervised_processes(self):
        # Substitute only the build step with a fixture executable. Every trial uses
        # the real v2 protocol, supervisor, signal status, selection and reducer.
        class Fixture(audit.App):
            def __init__(self, source, tmp, backend, timeout_ms):
                self.folder = self.build = source
                self.backend, self.timeout_ms, self.portable = backend, timeout_ms, False
                self.info = dict(driver_sha256="fixture")
                self.schema = dict(id="one", streams=dict(armed=dict(type="integer", kind="counter", per_tick=True)))
                self.config = dict(name="fixture", trace_schema=self.schema, isolated_sources=["program"])
                self.rules = dict(capacity=dict(stream="armed", within=[0, 1]))
                self.spec = dict(inputs=dict(arm=1, go=2, idle=0))
                self.selected = ["armed"]
                self.key = parity.sha(self.spec)

        (self.root / "bloodsport.json").write_text("{}")
        program = self.root / "program"
        prefix = """import json, os, sys, resource, time
from pathlib import Path
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
h = dict(hi=1,lo=2)
print(json.dumps(h),flush=True)
armed = 0
for tick, command in enumerate(json.load(sys.stdin)["commands"]):
    if command == "1":
        armed = 1
    if armed and command == "2":
        FAULT
    row = dict(checkpoint=dict(tick=tick,input_hash=h,state_hash=h),
               snapshot=dict(schema="state",payload="{}"),
               streams=[dict(tick=tick,kind="counter",stream="armed",payload=str(armed))])
    print(json.dumps(row), flush=True)
"""
        def run(name, fault):
            program.write_text("#!" + sys.executable + "\n" + prefix.replace("FAULT", fault))
            program.chmod(0o700)
            dest = self.root / name
            args = SimpleNamespace(output=dest, project=self.root, against=None, replay=None, recheck=None,
                                   timeout_ms=500, retries=1, backend="native")
            with patch.object(audit, "App", Fixture), redirect_stdout(io.StringIO()):
                stage = self.root / ("stage-" + name)
                stage.mkdir()
                status = runtime_case.run(args, stage, [2], 7, 24)
            self.assertEqual((dest / "failure.json").exists(), status == 1)
            return json.loads((dest / "report.json").read_bytes())

        crash = run("abort", "os.abort()")
        self.assertEqual(crash["indices"], [2, 4])
        self.assertEqual(crash["trials"][-1]["detail"], signal.SIGABRT)
        timeout = run("slow", "time.sleep(3)")
        self.assertEqual(timeout["status"], "runtime_timeout")
        self.assertEqual(len(timeout["trials"]), 2)
        flaky = run("flaky", "if not Path('once').exists(): Path('once').touch(); time.sleep(3)")
        self.assertEqual(flaky["status"], "runtime_unstable")
        self.assertFalse(flaky["minimal_in_prefix"])
        stale = run("stale", "if not Path('seen').exists(): Path('seen').touch(); os.abort()\n        sys.exit(19)")
        self.assertEqual(stale["status"], "runtime_unstable")
        self.assertEqual([r["reason"] for r in stale["trials"]], ["application_crash", "application_exit"])


if __name__ == "__main__":
    unittest.main()
