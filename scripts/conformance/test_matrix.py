"""Exercise evidence rejection without a graphics device or host compiler."""
import json
from pathlib import Path
import tempfile
import unittest

from matrix import fixtures, verify


class SelectionTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        for name, (_, expected) in fixtures.items():
            sdk = self.root / name / "sdk"
            sdk.mkdir(parents=True)
            lock = dict(revision="test", archive_sha256="kit",
                        hosts={p: {} for p in expected & {"gfx", "physics"}},
                        packages={p: dict(caps=[], allow_ffi=p == "physics") for p in expected})
            report = dict(revision="test", archive="kit", app=name, frames=1,
                          scenarios=[dict(recreated=True, native="a", wasm="a", max_rgb=0)])
            (sdk / "sdk.lock.json").write_text(json.dumps(lock))
            (sdk.parent / "report.json").write_text(json.dumps(report))

    def reject(self, filename, modify, reason):
        path = self.root / filename
        before = path.read_text()
        data = json.loads(before)
        modify(data)
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, reason):
            verify(self.root, "kit", "test")
        path.write_text(before)

    def test_closure(self):
        self.assertEqual(len(verify(self.root, "kit", "test")["results"]), 3)
        lock = "sweep/sdk/sdk.lock.json"
        self.reject(lock, lambda x: x["hosts"].update(physics={}), "dependency")
        self.reject(lock, lambda x: x["packages"].update(bs_world={}), "dependency")
        self.reject(lock, lambda x: x["packages"]["gfx"].update(allow_ffi=True), "grant")
        self.reject(lock, lambda x: x["packages"]["gfx"].update(caps=["Stdio"]), "grant")

    def test_provenance(self):
        self.reject("glider/sdk/sdk.lock.json", lambda x: x.update(revision="old"), "mixed")
        self.reject("mobile/report.json", lambda x: x.update(archive="old"), "mixed")
        self.reject("mobile/report.json", lambda x: x["scenarios"][0].pop("recreated"), "recovery")


if __name__ == "__main__":
    unittest.main()
