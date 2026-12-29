"""External workspaces, deterministic export and redaction tests."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

CLI = Path(__file__).resolve().with_name("bloodsport")


class Kit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, *args, ok=True):
        run = subprocess.run([CLI, *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0 if ok else 1, run.stderr)
        return run.stdout if ok else run.stderr

    def test_isolated(self):
        self.call("new", "jobs", "--template", "observable")
        source = self.root / "jobs"
        (source / "app/broken.blood").write_text("invalid syntax")
        self.call("check", "--project", "jobs", ok=False)
        self.call("check", "--project", "jobs", "--isolated")
        self.call("test", "--project", "jobs", "--scenario", "deadlines", "--isolated")
        self.call("run", "--project", "jobs", "--record", "proof.json", "--isolated")
        self.assertIn("verified 4 ticks", self.call("replay", "proof.json", "--project", "jobs", "--isolated"))
        (source / "outside").symlink_to(self.root / "proof.json")
        path = source / "bloodsport.json"
        data = json.loads(path.read_text())
        for bad in ("../proof.json", "outside", ".env", "/etc/hosts"):
            path.write_text(json.dumps(dict(data, isolated_sources=["workspace.blood", bad])))
            self.assertIn("regular relative", self.call("check", "--project", "jobs", "--isolated", ok=False))

    def test_export(self):
        case = self.root / "case"
        shutil.copytree(CLI.parent / "evidence/pixels/graphics", case)
        token = "private-credential-canary"
        for name in (".env", "key.txt", "browser.png", "trace.json"):
            (case / name).write_text(token)
        args = ["export-repro", "--template", "graphics", "--bundle", "case", "--output"]
        first = json.loads(self.call(*args, "first.zip"))
        path = case / "report.json"
        data = json.loads(path.read_text())
        data.update(browser=token, project=token, files={token:token})
        proof = json.loads((case / "reduced-trace.json").read_text())
        proof["rows"][0]["private"] = token
        proof["renderer"] = token
        def write(name, obj):
            raw = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
            (case / name).write_bytes(raw)
            return hashlib.sha256(raw).hexdigest()
        data["proof_sha256"] = write("reduced-trace.json", proof)
        write("report.json", data)
        second = json.loads(self.call(*args, "second.zip"))
        self.assertEqual(first["sha256"], second["sha256"])
        out = self.root / "outside"
        with ZipFile(self.root / "second.zip") as z:
            for item in z.namelist():
                self.assertNotIn(token.encode(), z.read(item))
                self.assertNotIn(str(self.root).encode(), z.read(item))
            z.extractall(out)
        def execute():
            return subprocess.run(["bash", "run.sh", "result.json"], cwd=out,
                                  text=True, capture_output=True)
        (out / "cli/app/unused.blood").write_text("invalid syntax")
        run = execute()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue(json.loads(run.stdout)["reproduced"])
        source = out / "cli/app/compare.blood"
        source.write_text(token)
        self.assertIn("digest mismatch: cli/app/compare.blood", execute().stderr)
        source.unlink()
        source.symlink_to(self.root / "case/key.txt")
        self.assertIn("linked source", execute().stderr)
        data["reduced_sha256"] = write("reduced.json", [dict(steps=1,input=token)])
        write("report.json", data)
        self.assertIn("private", self.call(*args, "unsafe.zip", ok=False))
        self.assertFalse((self.root / "unsafe.zip").exists())


if __name__ == "__main__":
    unittest.main()
