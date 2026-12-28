"""Exercise the installed command from outside the Bloodsport checkout."""
import json
import os
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().with_name("bloodsport")


class Workspace(unittest.TestCase):
    def test_programs(self):
        with tempfile.TemporaryDirectory() as temp:
            def call(*args, ok=True):
                p = subprocess.run([CLI, *args], cwd=temp, text=True, capture_output=True)
                self.assertEqual(p.returncode, 0 if ok else 1, p.stderr)
                return p.stdout if ok else p.stderr

            registry = json.loads(call("describe"))
            self.assertIn("mesh", registry["renderers"])
            for name in ("minimal", "observable"):
                self.assertIn(name, registry["templates"])
                folder = Path(temp) / name
                config = json.loads(call("new", name, "--template", name))
                # Both starter templates can run without the optional world package.
                self.assertFalse((folder / "extras/world").exists())
                self.assertNotIn("bs_world", (folder / "app/package.blood").read_text())
                self.assertEqual(config, json.loads(call("describe", "--project", name)))
                call("new", name, "--template", name, ok=False)
                call("check", "--project", name)
                call("test", "--project", name)
                report = json.loads(call("bench", "--project", name, "--repeat", "2"))
                self.assertEqual(len(report["samples_ns"]), 2)
                self.assertGreater(report["median_ns"], 0)
                self.assertEqual(report["name"], config["name"])
                if config["protocol"] == "native":
                    self.assertTrue(json.loads(call("doctor", "--project", name))["ok"])
                    call("build", "--project", name, "--output", "export")
                    self.assertEqual(subprocess.check_output([Path(temp) / "export/starter"]), b"ticks=2\n")
                    call("build", "--project", name, "--output", "export", ok=False)
                    self.assertEqual(call("run", "--project", name), "ticks=2\n")
                    self.assertFalse((folder / "extras/replay").exists())
                else:
                    self.assertTrue((folder / "extras/replay/LICENSE.bloodshot").is_file())
                    call("run", "--project", name, "--record", "record")
                    self.assertIn("verified 3 ticks", call("replay", "record", "--project", name,
                                                          "--from-tick", "1"))
                    self.assertEqual(len(json.loads(call("inspect", "record", "--list"))), 3)
                    schema = json.loads(call("inspect", "record", "--schema"))
                    self.assertEqual(schema, config["trace_schema"])
                    options = ["--project", name, "--scenario", "deadlines"]
                    expected = json.loads(call("test", *options))
                    self.assertEqual(expected["assertions"], 4)
                    report = json.loads(call("bench", *options, "--repeat", "3"))
                    self.assertEqual(report["verified"], expected)
                    self.assertEqual(report["p95_ns"], max(report["samples_ns"]))
                    path = folder / "bloodsport.json"
                    config["scenarios"]["deadlines"]["expect"][0]["values"] = [True]
                    path.write_text(json.dumps(config))
                    self.assertIn("mismatch at tick 0", call("test", *options, ok=False))
                    self.assertIn("mismatch at tick 0", call("bench", *options, ok=False))
                    schema["streams"]["queue.released"]["type"] = "object"
                    config["trace_schema"] = schema
                    path.write_text(json.dumps(config))
                    self.assertIn("trace schema differs", call("replay", "record", "--project", name,
                                                              ok=False))
                    self.assertIn("invalid stream", call("run", "--project", name, "--record",
                                                        "bad", ok=False))
                    self.assertFalse((Path(temp) / "bad").exists())
                    config["name"] = "different"
                    (folder / "bloodsport.json").write_text(json.dumps(config))
                    self.assertIn("does not match", call("replay", "record", "--project", name, ok=False))

    def test_native_program(self):
        """A program owns its input, and an interrupt leaves no process or build behind."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()  # macOS reaches its temporary folder through a link.
            env = dict(os.environ, TMPDIR=temp)
            subprocess.run([CLI, "new", "app"], cwd=root, check=True, stdout=subprocess.DEVNULL)
            source = root / "app/app/main.blood"
            source.write_text("""namespace starter
pub fn main() -> u8 needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out(std.sys.Stdio.read_all_bytes(100)?)?
    7
}
""")
            run = subprocess.run([CLI, "--diagnostics", "exit.json", "run", "--project", "app"], cwd=root,
                                 env=env, input=b"typed", capture_output=True)
            self.assertEqual((run.returncode, run.stdout), (1, b"typed"), run.stderr)
            report = json.loads((root / "exit.json").read_text())
            self.assertEqual(report["code"], "process_failed")
            self.assertEqual(report["details"]["tool_exit"], 7)
            self.assertEqual(report["recovery"], [[str(CLI), "doctor", "--project", str(root / "app")]])

            source.write_text("""namespace starter
pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out("ready\\n")?
    while true {}
}
""")
            run = subprocess.run([CLI, "--diagnostics", "limit.json", "run", "--project", "app", "--timeout-ms", "500"],
                                 cwd=root, env=env, capture_output=True, timeout=60)
            self.assertEqual((run.returncode, run.stdout), (1, b"ready\n"), run.stderr)
            self.assertEqual(json.loads((root / "limit.json").read_text())["code"], "application_timeout")
            self.assertEqual(list(root.glob(".bloodsport*")), [])

            # The terminal sends an interrupt to the whole group, but a supervisor stops only the command.
            # A shell starts background jobs with the interrupt ignored, so restore it.
            for stop, send in ((signal.SIGINT, os.killpg), (signal.SIGTERM, os.kill)):
                with self.subTest(stop), subprocess.Popen(
                        [CLI, "run", "--project", "app"], cwd=root, env=env, text=True, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, start_new_session=True,
                        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)) as run:
                    self.assertEqual(run.stdout.readline(), "ready\n")
                    send(run.pid, stop)
                    self.assertEqual(run.wait(timeout=10), -stop)
                    # The program shares the output pipe, so the end of the pipe proves that it stopped.
                    self.assertEqual(run.stdout.read(), "")
                    self.assertEqual(list(root.glob(".bloodsport*")), [])


if __name__ == "__main__":
    unittest.main()
