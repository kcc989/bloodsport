"""Exercise the recorder package and bounded codec independently of a checkout."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import actions
from verify import verify

CLI = Path(__file__).resolve().parents[1]/"bloodsport"


def install(archive, dest):
    run = subprocess.run([CLI, "kit", archive, "--recorder", dest], capture_output=True, text=True)
    if run.returncode:
        raise ValueError(run.stderr)
    return json.loads(run.stdout)


class RecorderPackage(unittest.TestCase):
    def test_roundtrip(self):
        mapping = actions.Map("signal.1", {"start": "ArrowLeft", "stop": "Space"}, 30, 64)
        recorder = actions.Recorder(mapping)
        for event in [(1,40,100),(2,40,101),(1,4,102),(1,80,103),(1,40,100000100)]:
            recorder.event(*event)
        raw = mapping.encode(recorder.record())
        self.assertNotIn(b"ArrowLeft",raw)
        self.assertNotIn(b"Space",raw)
        self.assertEqual(mapping.decode(raw)["events"], [
            dict(action="start",tick=0,held=True),dict(action="start",tick=3,held=False)])
        other = actions.Map("signal.1", {"start": "ArrowRight", "stop": "ArrowDown"}, 30, 64)
        self.assertEqual(other.decode(raw), recorder.record())
        for bad in (raw.replace(b'"tick": 0',b'"tick": 0, "tick": 0'),
                    raw.replace(b'"tick": 0',b'"tick": false'),
                    raw.replace(b'"tick": 0',b'"tick": 0, "raw": "private"'),
                    raw.replace(b"signal.1",b"signal.2"), raw+b" "*16384):
            with self.assertRaises(ValueError):
                mapping.decode(bad)
        events = [dict(action="start",tick=i,held=i%2 == 0) for i in range(64)]
        self.assertEqual(mapping.decode(mapping.encode(mapping.record(events)))["events"],events)
        with self.assertRaisesRegex(ValueError, "too many"):
            mapping.encode(mapping.record(events + events[:1]))

    def test_portable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root/"kit.tar.gz"
            subprocess.run([CLI, "kit", archive, "--with-hosts"], check=True)
            package = root/"package"
            report = install(archive, package)
            self.assertEqual(report["examples"], [])
            dest = package.rename(root/"relocated")
            self.assertEqual(verify(dest),report)
            cli = dest/"tools/cli"
            self.assertEqual(list(cli.iterdir()),[cli/"recording"])
            code = """import sys
sys.path.insert(0, "relocated/tools/cli")
from recording.actions import Map
m = Map("switch.2", {"toggle":"Space"})
assert m.decode(m.encode(m.record([]))) == m.record([])
"""
            subprocess.run([sys.executable,"-IS", "-c", code], cwd=root, check=True)
            self.assertEqual(json.loads(subprocess.check_output(
                [sys.executable,"-IS",cli/"recording/verify.py"], cwd=root)),report)
            with self.assertRaisesRegex(ValueError, "already exists"):
                install(archive, dest)
            for path in (cli/"recording/actions.py", dest/"sdk/backends/platform-web/host.js",
                         dest/"sdk/backends/platform-native/window.h"):
                old = path.rename(root/"missing")
                with self.assertRaisesRegex(ValueError, "missing"):
                    verify(dest)
                old.rename(path)
            self.assertEqual(verify(dest),report)
            extra = cli/"recording/other.py"
            extra.write_text("# unregistered")
            with self.assertRaisesRegex(ValueError, "unexpected"):
                verify(dest)


if __name__ == "__main__":
    unittest.main()
