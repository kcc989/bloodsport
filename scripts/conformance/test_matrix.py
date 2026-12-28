"""Exercise evidence rejection without a graphics device or host compiler."""
import json
from pathlib import Path
import tempfile
import unittest

from matrix import fixtures, verify, sha, recheck


class SelectionTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        for name, (_, expected) in fixtures.items():
            sdk = self.root / name / "sdk"
            sdk.mkdir(parents=True)
            lock = dict(revision="test", archive_sha256="kit",
                        hosts={p: {} for p in expected & {"gfx"}},
                        packages={p: dict(caps=["Scheduler"] if p in ("physics", "bbox3d") else [], allow_ffi=False)
                                  for p in expected})
            lock["gfx_adapters"] = ["indexed", "native"] if name == "mobile" else ["native", "triangle"]
            (sdk / "sdk.lock.json").write_text(json.dumps(lock))
            app = sdk.parent
            (app / "web").mkdir()
            for path in ("libtrace.so", "web/app.wasm", "capture", "trace.h",
                         "workspace.blood", "rebuild.py", "check.py", "native-0.png", "browser-0.png"):
                (app / path).write_bytes(b"fixture")
            (app / "web/conformance.json").write_text(json.dumps(dict(
                name=name, frames=1, scenarios=[dict(label="case", capture=0)])))
            report = dict(revision="test", archive="kit", app=name, frames=1,
                          native_adapter=["cpu"], browser="test", adapter="software",
                          pointer_tips=[1, 2, 3], sha256={p: sha(app / p) for p in
                              ("libtrace.so", "web/app.wasm", "sdk/sdk.lock.json")},
                          scenarios=[dict(label="case", tick=0, recreated=True,
                                          native="a", wasm="a", max_rgb=0)])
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
        self.assertEqual(len(verify(self.root, "kit", "test")["results"]), 4)
        lock = "sweep/sdk/sdk.lock.json"
        self.reject(lock, lambda x: x["hosts"].update(physics={}), "dependency")
        self.reject(lock, lambda x: x["packages"].update(bs_world={}), "dependency")
        self.reject(lock, lambda x: x["packages"]["gfx"].update(allow_ffi=True), "grant")
        self.reject(lock, lambda x: x["packages"]["gfx"].update(caps=["Stdio"]), "grant")

    def test_evidence(self):
        self.reject("edges/report.json", lambda x: x.pop("pointer_tips"), "pointer")
        self.reject("mobile/sdk/sdk.lock.json", lambda x: x.update(gfx_adapters=["lit"]), "adapter")
        self.reject("mobile/report.json", lambda x: x["scenarios"].clear(), "capture")
        self.reject("glider/report.json", lambda x: x["scenarios"][0].update(max_rgb=2), "capture")
        (self.root / "sweep/web/app.wasm").write_bytes(b"different")
        with self.assertRaisesRegex(ValueError, "artifact"):
            verify(self.root, "kit", "test")

    def test_saved_capture(self):
        kit = self.root / "kit.tar.gz"
        kit.write_bytes(b"kit")
        for name in fixtures:
            for path, key in (("sdk/sdk.lock.json", "archive_sha256"), ("report.json", "archive")):
                file = self.root / name / path
                data = json.loads(file.read_text())
                data[key] = sha(kit)
                if key == "archive":
                    data["sha256"]["sdk/sdk.lock.json"] = sha(self.root / name / "sdk/sdk.lock.json")
                file.write_text(json.dumps(data))
        summary = verify(self.root, sha(kit), "test")
        (self.root / "matrix.json").write_text(json.dumps(summary))
        recheck(self.root)
        (self.root / "glider/browser-0.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "saved matrix"):
            recheck(self.root)

    def test_provenance(self):
        self.reject("glider/sdk/sdk.lock.json", lambda x: x.update(revision="old"), "mixed")
        self.reject("mobile/report.json", lambda x: x.update(archive="old"), "mixed")
        self.reject("mobile/report.json", lambda x: x["scenarios"][0].pop("recreated"), "recovery")


if __name__ == "__main__":
    unittest.main()
