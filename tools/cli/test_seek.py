"""Run the public named-action CLI in external Blood projects. Requires Pillow for Rail."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")


class Search(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, *args, code=0, stdin=None, error=None):
        result = subprocess.run([CLI, *args], cwd=self.root, text=True, input=stdin,
                                capture_output=True, timeout=120)
        self.assertEqual(result.returncode, code, result.stderr)
        if error:
            self.assertIn(error, result.stderr)
        return result.stdout

    def read(self, name):
        return json.loads((self.root / name).read_bytes())

    def test_comparison(self):
        caps = json.loads(self.call("describe"))["seek"]
        cfg = json.loads(self.call("new", "app", "--template", "rail"))
        self.assertEqual(caps["protocol"], cfg["search"]["protocol"])
        cmd = ("seek", "--project", "app", "--isolated", "--objective", "turnaround", "--steps", "5")
        policies = ("--policy", "first", "--policy", "uniform", "--policy", "breadth",
                    "--seed", "3", "--seed", "5")
        first = json.loads(self.call(*cmd, *policies, "--capture", "--output", "runs"))
        again = json.loads(self.call(*cmd, *policies, "--output", "again"))
        self.assertEqual(first["results"], again["results"])
        self.assertEqual([r["reached"] for r in first["results"]], [False]*4+[True]*2)
        self.assertNotEqual(first["results"][2]["actions"], first["results"][3]["actions"])
        self.assertIn("4/timeline.html", (self.root / "runs/index.html").read_text())
        win = self.root / "runs/4"
        manifest = self.read("runs/4/manifest.json")
        for name, digest in manifest["files_sha256"].items():
            self.assertEqual(hashlib.sha256((win / name).read_bytes()).hexdigest(), digest)
        self.assertEqual(len(list(win.glob("*.png"))), 5)
        self.assertEqual(self.read("runs/4/actions.json"), ["approach", "approach", "clear", "cruise", "cruise"])
        for option, path in [("--replay", "runs/4"), ("--actions", "runs/4/actions.json")]:
            self.call(*cmd, option, path, "--output", option[2:])
            self.assertEqual(self.read(option[2:] + "/0/trace.json"), self.read("runs/4/trace.json"))
        manual = "".join(json.dumps(dict(action=a)) + "\n" for a in self.read("runs/4/actions.json"))
        replies = self.call(*cmd, "--interactive", "--output", "operator", stdin=manual)
        self.assertEqual(json.loads(replies.splitlines()[1])["legal"], ["creep", "approach"])
        self.assertEqual(self.read("operator/0/trace.json"), self.read("runs/4/trace.json"))
        self.call(*cmd, "--interactive", "--output", "bad", stdin='{"action":"clear"}\n',
                  code=1, error="illegal action at input 0")
        self.call(*cmd, "--interactive", "--output", "stop", code=1,
                  stdin='{"action":"creep"}\n{"stop":true}\n')
        self.assertEqual(self.read("stop/0/actions.json"), ["creep"])
        self.assertEqual(self.read("stop/report.json")["results"][0]["reason"], "commands")
        limited = json.loads(self.call(*cmd, "--budget", "1", "--output", "short", code=1))
        self.assertEqual(limited["results"][0]["reason"], "budget")
        (win / "trace.json").write_text("{}")
        self.call(*cmd, "--replay", win, "--output", "bad", code=1, error="changed public trace")
        self.assertFalse((self.root / "bad").exists())

    def test_independent_queue(self):
        cfg = json.loads(self.call("new", "app", "--template", "observable"))
        source = self.root / "app/app/main.blood"
        source.write_text(source.read_text().replace("        let streams = [", """        let legal: Vec<str> = []
        if queue.deadlines.len() > 0 { legal.push("wait") }
        let streams = [
            bs_inspector.event("available", tick, legal),
            bs_inspector.event("private", tick, "hidden-marker"),"""))
        cfg["trace_schema"]["streams"].update(available=dict(kind="event", type="array", per_tick=True),
                                             private=dict(kind="event", type="string", per_tick=True))
        cfg["search"] = dict(protocol="bloodsport.search.1", initial=["submit"], legal="available",
                             actions=dict(submit=dict(advance=1, delays=[3]), wait=dict(advance=1, delays=[])),
                             observe=["queue.released"],
                             objectives=dict(release=[dict(stream="queue.released", values=[[3]])]))
        path = self.root / "app/bloodsport.json"
        path.write_text(json.dumps(cfg))
        cmd = ("seek", "--project", "app", "--objective", "release", "--isolated")
        report = self.call(*cmd, "--output", "proof")
        self.assertEqual(self.read("proof/0/actions.json"), ["submit", "wait", "wait"])
        self.assertEqual(self.read("proof/0/trace.json")["ticks"][-1]["legal"], [])
        text = report + "".join(p.read_text() for p in (self.root / "proof").rglob("*") if p.is_file())
        for name in ("snapshot", "state_hash", "queue.pending", "hidden-marker", "delays"):
            self.assertNotIn(name, text)
        cfg["search"]["objectives"]["release"] = [dict(stream="private", values=["hidden-marker"])]
        path.write_text(json.dumps(cfg))
        self.call(*cmd, "--output", "bad", code=1, error="public observations")


if __name__ == "__main__":
    unittest.main()
