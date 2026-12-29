"""Opt-in end-to-end diagnostics exercise. Requires the physics and browser toolchains."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")


class Diagnostics(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="external app ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.index = 0

    def call(self, *args, code="ok", status=0, env=None):
        self.index += 1
        path = self.root / f"{self.index}.json"
        proc = subprocess.run([CLI, "--diagnostics", path, *args], cwd=self.root,
                              capture_output=True, timeout=600, env=env)
        self.assertEqual(proc.returncode, status, proc.stderr[-2048:])
        report = json.loads(path.read_bytes())
        self.assertEqual(report["format"], "bloodsport.diagnostics.1")
        self.assertEqual(report["exit"], status)
        self.assertEqual(report["code"], code, report)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        return report, proc

    def recover(self, report):
        self.assertTrue(report["recovery"])
        for command in report["recovery"]:
            self.assertIn(command[0], [sys.executable, str(CLI)])
            subprocess.run(command, cwd=self.root, check=True, stdout=subprocess.DEVNULL, timeout=600)

    def test_external(self):
        subprocess.run([CLI, "kit", "core"], cwd=self.root, check=True)
        for name in ("minimal", "rail", "observable", "decisions", "graphics", "physics"):
            with self.subTest(template=name):
                error = "invalid_kit" if name == "graphics" else "missing_package"
                result, _ = self.call("new", name, "--template", name, "--kit", "core", code=error, status=1)
                if name == "minimal":
                    self.assertEqual(result["details"]["missing"], ["bs_clock"])
                self.assertFalse((self.root / name).exists())
                self.recover(result)
                project = self.root / name
                check = ("check", "--project", name)
                self.call(*check, "--isolated")
                source = next(p for p in sorted((project / "app").glob("*.blood")) if p.name != "package.blood")
                saved = source.read_bytes()
                source.write_bytes(saved + b"\npub fn broken( {\n")
                direct = subprocess.run(["blood", "check"], cwd=project, capture_output=True, timeout=60)
                self.assertNotEqual(direct.returncode, 0)
                result, failed = self.call(*check, code="compiler_failed", status=1)
                self.assertEqual(result["details"]["tool_exit"], direct.returncode)
                self.assertIn(b"broken", direct.stderr + direct.stdout)
                self.assertEqual(failed.stdout, direct.stdout)
                self.assertTrue(failed.stderr.startswith(direct.stderr), failed.stderr)
                source.write_bytes(saved)
                self.recover(result)
                self.call("test", "--project", name)

        minimal = ("--project", "minimal")
        report, _ = self.call("build", *minimal, "--target", "web", "--output", "bin",
                              code="unsupported_host", status=1)
        self.recover(report)
        self.assertEqual(subprocess.check_output([self.root / "bin/starter"]), b"ticks=2\n")
        report, _ = self.call("run", *minimal, "--record", "unsupported",
                              code="unsupported_capability", status=1)
        self.recover(report)
        report, _ = self.call("doctor", *minimal, env=dict(os.environ, BLOOD_CC="/missing/cc"),
                              code="probe_failed", status=1)
        self.assertEqual(list(report["details"]["tools"]), ["cc"])
        self.recover(report)
        data = self.root / "input.json"
        data.write_text("[\n!")
        report, _ = self.call("run", "--project", "observable", "--inputs", data, code="invalid_json", status=1)
        self.assertEqual(report["details"]["line"], 2)
        data.write_text('[{"advance":1,"delays":[1]}]')
        self.recover(report)
        self.call("run", "--project", "observable", "--inputs", data)
        registration = self.root / "observable/bloodsport.json"
        original = registration.read_bytes()
        app = json.loads(original)
        app["scenarios"]["deadlines"]["expect"][0]["values"] = [9]
        registration.write_text(json.dumps(app))
        report, _ = self.call("test", "--project", "observable", "--scenario", "deadlines",
                              code="scenario_failed", status=1)
        self.assertEqual(report["details"]["stream"], "queue.pending")
        registration.write_bytes(original)
        self.recover(report)
        for backend in ("native", "web"):
            self.invariant(backend)
            self.physics(backend)

    def invariant(self, backend):
        path = self.root / "graphics/app/lib.blood"
        original = path.read_text()
        path.write_text(original.replace("* 0.36", "* 0.60"))
        report, _ = self.call("audit", "--backend", backend, "--project", "graphics", "--steps", "4",
                              "--seed", "1", "--output", backend, code="invariant_failed", status=1)
        self.assertEqual(report["details"]["invariant"], "extent")
        replay, recheck = report["recovery"]
        broken = self.root / "corrupt.json"
        broken.write_text("{")
        self.call("audit", "--backend", backend, "--project", "graphics", "--replay", broken,
                  "--output", "invalid", code="invalid_json", status=2)
        self.assertFalse((self.root / "invalid").exists())
        _, run = self.call(*replay[1:], code="invariant_failed", status=1)
        self.assertTrue(json.loads(run.stdout)["results"][0]["exact_failure"])
        path.write_text(original)
        self.call(*recheck[1:])

    def physics(self, backend):
        project = ("--project", "physics")
        folder = self.root / (backend + "-build")
        self.call("build", *project, "--target", backend, "--output", folder)
        if backend == "native":
            receipt = folder / "solver-build.json"
            original = receipt.read_bytes()
            receipt.write_text("[]")
            report, _ = self.call("seek", *project, "--build", folder, "--output", "invalid",
                                  "--objective", "ascent", code="stale_artifact", status=1)
            self.assertIn("solver-build.json requires", report["message"])
            self.assertFalse((self.root / "invalid").exists())
            self.recover(report)
            shutil.rmtree(str(folder) + ".rebuilt")
            receipt.write_bytes(original)
        artifact = folder / ("libscene.so" if backend == "native" else "scene.wasm")
        with artifact.open("ab") as stream:
            stream.write(b"stale")
        (self.root / "jump.json").write_text('[{"steps":8},{"steps":3,"key":"Space"}]')
        rewind = ("rewind", *project, "--backend", backend, "--inputs", "jump.json", "--at", "1",
                  "--output", backend + "-save", "--build")
        report, _ = self.call(*rewind, folder, code="stale_artifact", status=1)
        self.assertEqual(report["details"]["artifact"], artifact.name)
        self.recover(report)
        _, run = self.call(*rewind, str(folder) + ".rebuilt")
        self.assertEqual(json.loads(run.stdout)["verified_suffix"], 1)

    def test_exclusive(self):
        path = self.root / "kept"
        path.write_text("unrelated")
        proc = subprocess.run([CLI, "--diagnostics", path, "new", "unused"], cwd=self.root, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse((self.root / "unused").exists())
        self.assertEqual(path.read_text(), "unrelated")


if __name__ == "__main__":
    unittest.main()
