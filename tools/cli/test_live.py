"""Black-box inspector protocol checks on separate WebGPU workspaces."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")


class Live(unittest.TestCase):
    def start(self, name, *flags):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / name
        subprocess.check_output([CLI, "new", name, "--template", name], cwd=temp.name)
        self.proc = subprocess.Popen([CLI, "live", "--project", name, *flags], cwd=temp.name,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop)
        message = json.loads(self.proc.stdout.readline())
        self.assertTrue(message["ready"])
        self.assertEqual(message["state"]["revision"], 0)
        return message

    def stop(self):
        if self.proc.poll() is None:
            self.proc.stdin.close()
            self.proc.wait(timeout=20)
        self.proc.stdout.close()

    def ask(self, request, ok=True):
        print(json.dumps(request), file=self.proc.stdin, flush=True)
        response = json.loads(self.proc.stdout.readline())
        self.assertIs(response["ok"], ok, response)
        return response.get("state")

    def finish(self, code):
        self.stop()
        self.assertEqual(self.proc.returncode, code)

    def test_default(self):
        msg = self.start("graphics")
        self.assertFalse(msg["reload"] or msg["tuning"])
        self.ask(dict(op="set", fields=dict(scale=.5), revision=0), False)
        self.ask(dict(op="reload", revision=0), False)
        self.ask(dict(op="eval", script="unused"), False)
        self.assertEqual(self.ask(dict(op="get"))["revision"], 0)
        self.finish(1)

    def test_set(self):
        before = self.start("graphics", "--allow-tuning")["state"]
        for fields in ({"scale":2}, {"scale":True}, {"scale":.2}, {"unknown":1},
                       {"scale":.5,"path":"ignored"}, {"scale":"0.5"}):
            self.ask(dict(op="set", fields=fields, revision=0), False)
        self.ask(dict(op="reload", revision=0), False)
        after = self.ask(dict(op="set", fields=dict(scale=.5), revision=0))
        self.assertEqual(after["observations"]["radius"], before["observations"]["radius"] / 2)
        self.ask(dict(op="set", fields=dict(scale=.75), revision=0), False)
        self.assertEqual(self.ask(dict(op="get"))["revision"], 1)
        self.finish(1)

    def test_reload(self):
        before = self.start("physics", "--allow-reload")["state"]
        content = self.folder / "web/content.json"
        data = json.loads(content.read_text())
        self.ask(dict(op="set", fields=dict(scale=.5), revision=0), False)
        self.ask(dict(op="reload", path="other", revision=0), False)
        content.write_text(json.dumps(dict(data, snapshot="wrong")))
        self.ask(dict(op="reload", revision=0), False)
        content.unlink()
        content.symlink_to(self.folder / "bloodsport.json")
        self.ask(dict(op="reload", revision=0), False)
        content.unlink()
        self.assertEqual(self.ask(dict(op="get"))["revision"], 0)
        content.write_text(json.dumps(dict(data, fields=dict(scale=.5))))
        after = self.ask(dict(op="reload", revision=0))
        self.assertEqual(after["revision"], 1)
        self.assertGreater(after["observations"]["frame"], before["observations"]["frame"])
        self.assertAlmostEqual(after["observations"]["radius"], before["observations"]["radius"]/2, 3)
        self.finish(1)

    def test_success(self):
        self.start("graphics", "--allow-tuning", "--allow-reload")
        self.ask(dict(op="set", fields=dict(scale=.25), revision=0))
        self.assertEqual(self.ask(dict(op="reload", revision=1))["fields"]["scale"], 1)
        self.finish(0)


if __name__ == "__main__":
    unittest.main()
