"""Public CLI discovery and selection from a committed source archive."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")
SDK = CLI.parents[2] / "scripts/sdk.py"


class Guide(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, *args, error=None):
        run = subprocess.run([CLI, *args], cwd=self.root, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, int(bool(error)), run.stderr)
        if error:
            self.assertIn(error, run.stderr)
        else:
            return json.loads(run.stdout)

    def test_guide(self):
        report = self.cli("api", "--guide")
        self.assertFalse(report["host_matrix"]["local_probe"])
        self.assertTrue(any("Chromium" in x["host"] for x in report["host_matrix"]["rows"]))
        packages = {x["package"]: x for x in report["packages"]}
        self.assertEqual(packages["bs_clock"]["pack_flags"], ["--with-extras"])
        self.assertEqual(packages["physics"]["pack_flags"], ["--with-hosts"])
        self.assertTrue(packages["physics"]["allow_ffi"])
        self.assertIn("triangle", packages["gfx"]["host_adapters"])
        self.assertIn("rail", self.cli("describe")["kit_templates"])
        self.assertIn("physics", self.cli("describe")["kit_templates"])
        self.assertTrue(any(r["name"] == "bs_custom_world" for r in packages["bs_clock"]["examples"]))
        for package in packages.values():
            self.assertIsNotNone(package["listed_tests"], package["package"])
            self.assertEqual(len(package["checks"]),
                             1 if not package["listed_tests"] else 2 if package["ffi_packages"] != [] else 3)
        for name, symbol in (("bs_clock", "bs_clock.advance"), ("physics", "physics.World.commands")):
            api = ("api", "--package", name, "--symbol", symbol)
            direct = self.cli(*api)["symbols"]
            via = self.cli(*api, "--guide")["packages"][0]
            self.assertEqual(via["matches"], 1)
            self.assertEqual(via["symbols"][0]["sig"], direct[0]["sig"])
        self.cli("api", "--guide", "--package", "bs_clock", "--symbol", "gfx.submit", error="no public symbol")
        self.cli("api", "--guide", "--examples", error="use --guide")

    def test_install(self):
        def pack(name, *args):
            subprocess.run([sys.executable, SDK, name, *args], cwd=self.root, check=True)
        pack("core")
        pack("all", "--with-extras", "--with-hosts")
        subprocess.run(["tar", "xzf", "all"], cwd=self.root, check=True)
        nested = self.cli("api", "--guide", "--workspace", "bloodsport", "--package", "sensing")
        row = nested["packages"][0]
        self.assertFalse(row["allow_ffi"])
        self.assertEqual(row["ffi_packages"], ["physics"])
        self.assertEqual(len(row["checks"]), 2)
        self.assertTrue(all(s["file"].startswith("packages/physics/sensing/") for s in row["symbols"]))
        for template in ("minimal", "observable", "decisions", "rail", "graphics", "physics"):
            create = ("new", template, "--template", template, "--kit")
            self.cli(*create, "core", error="--with-" if template != "graphics" else "host")
            project = self.root / template
            self.assertFalse(project.exists())
            cfg = self.cli(*create, "all")
            self.cli(*create, "all", error="new project directory")
            self.assertTrue(all(path.startswith("sdk/") or path.startswith(("app/", "web/"))
                                or path in ("workspace.blood", "content.json", "build.py", "rust-toolchain.toml") for path in cfg["isolated_sources"]))
            lock = json.loads((project / "sdk/sdk.lock.json").read_bytes())
            self.assertEqual(cfg["kit"]["requested"], lock["requested"])
            self.assertEqual(cfg["kit"]["archive_sha256"], lock["archive_sha256"])
            subprocess.run([CLI, "check", "--project", project, "--isolated"], check=True, cwd=self.root)
        self.assertEqual(set(lock["requested"]), {"input", "gfx", "physics", "platform_web"})
        self.assertEqual(lock["gfx_adapters"], ["triangle"])
        self.assertFalse((project / "solver").exists())
        command = [sys.executable, SDK, "all", "--audit", project / "sdk",
                   "--gfx-adapter", "triangle", *(a for k in lock["requested"] for a in ("--package", k))]
        bridge = project / "sdk/backends/physics-rapier/src/checkpoint.rs"
        bridge.rename(self.root / "saved.rs")
        audit = subprocess.run(command, cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(audit.returncode, 0)
        self.assertIn("checkpoint.rs", audit.stderr)
        # The standalone rebuild must reject damage before invoking a compiler.
        direct = subprocess.run([sys.executable, "-I", project / "build.py", "--target", "native",
                                 "--output", "bad"], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(direct.returncode, 1)
        self.assertIn("missing SDK source", direct.stderr)
        self.cli("build", "--project", project, "--target", "native", "--output", "bad",
                 error="missing SDK source")
        self.assertFalse((self.root / "bad").exists())
        (self.root / "saved.rs").rename(bridge)
        subprocess.run(command, cwd=self.root, check=True, stdout=subprocess.DEVNULL)
        api = self.cli("api", "--guide", "--workspace", "rail", "--package", "bs_clock")
        self.assertEqual(api["packages"][0]["path"], "sdk/extras/clock")
        self.assertNotIn("pack_flags", api["packages"][0])


if __name__ == "__main__":
    unittest.main()
