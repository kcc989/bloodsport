"""Run the Blood `api` command from outside the checkout, without Python packages."""
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")


class Api(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, *args, status=0):
        run = subprocess.run([CLI, *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(run.returncode, status, run.stderr)
        return run.stderr if status else json.loads(run.stdout)

    def test_checkout(self):
        packages = {p["name"]: p for p in self.call("api")["packages"]}
        self.assertEqual(list(packages), sorted(packages))
        self.assertEqual(packages["input"]["source"], dict(kind="workspace", path="packages/input"))
        self.assertFalse(packages["physics"]["allow_ffi"])
        self.assertTrue(packages["platform_native"]["allow_ffi"])

        found = self.call("api", "--search", " BS_clock.Advance ", "--limit", "1")
        self.assertEqual([s["name"] for s in found["symbols"]], ["bs_clock.advance"])
        self.assertGreaterEqual(found["total"], 1)
        self.assertIn("bs_custom_world", [e["name"] for e in found["examples"]])

        users = self.call("api", "--examples", "--package", "bs_clock")["examples"]
        self.assertTrue(users and all("bs_clock" in e["deps"] for e in users))

        decode = self.call("api", "--package", "input", "--symbol", "input.decode")
        self.assertEqual(decode["package"]["name"], "input")
        self.assertIn("Option<Event>", decode["symbols"][0]["sig"])

    def test_other_workspace(self):
        self.call("new", "jobs", "--template", "observable")
        names = [p["name"] for p in self.call("api", "--workspace", "jobs")["packages"]]
        self.assertEqual(names, ["bs_dispatch", "bs_inspector", "bs_replay"])

    def test_refusals(self):
        for args, message in (
                (["--symbol", "x"], "use --symbol with --package"),
                (["--search", " "], "expected nonempty search text"),
                (["--search", "a", "--limit", "201"], "a limit of 1..200"),
                (["--package", "../db"], "invalid package name"),
                (["--package", "nope"], "not found"),
                (["--package", "nope", "--examples"], "unknown workspace package"),
                (["--package", "input", "--symbol", "input.none"], "no public symbol input.none in input"),
                (["--workspace", "."], "expected a Blood workspace root")):
            with self.subTest(args=args):
                self.assertIn(message, self.call("api", *args, status=1))
        self.assertIn("--limit", self.call("api", "--limit", "many", status=2))

    def test_diagnostics(self):
        self.call("--diagnostics", "ok.json", "api", "--package", "input")
        self.call("--diagnostics=bad.json", "api", "--package", "nope", status=1)
        ok, bad = (json.loads((self.root / name).read_text()) for name in ("ok.json", "bad.json"))
        self.assertEqual(ok, dict(format="bloodsport.diagnostics.1", command="api", details={},
                                  code="ok", exit=0, recovery=[]))
        self.assertEqual((bad["code"], bad["exit"]), ("compiler_failed", 1))
        self.assertEqual(bad["details"], dict(tool="blood", operation="pkg", tool_exit=1))
        self.assertEqual(stat.S_IMODE(os.stat(self.root / "ok.json").st_mode), 0o600)
        self.call("--diagnostics", "ok.json", "api", status=1)
        self.assertEqual(json.loads((self.root / "ok.json").read_text()), ok)


if __name__ == "__main__":
    unittest.main()
