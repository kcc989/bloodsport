"""Opt-in contract checks with jsonschema and an independently extracted source kit."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from jsonschema import Draft202012Validator, ValidationError

CLI = Path(__file__).resolve().with_name("bloodsport")
ROOT = CLI.parents[2]


class Discovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def command(self, *args):
        return json.loads(subprocess.check_output([CLI, *args], cwd=self.root))

    def validator(self, name, project):
        schema = self.command("schema", name, "--project", project)
        Draft202012Validator.check_schema(schema)
        return Draft202012Validator(schema)

    def test_assertions(self):
        schema = self.command("schema", "play-assertions")
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for path in (CLI.parent / "players").glob("*.json"):
            for case in json.loads(path.read_text())["scenarios"].values():
                validator.validate(case["expect"])
        row = dict(tick=0, stream="width", within=[1, 10])
        validator.validate([row])
        with self.assertRaises(ValidationError):
            validator.validate([dict(row, values=[10])])

    def test_kit(self):
        archive = self.root / "kit.tar.gz"
        subprocess.run([sys.executable, ROOT / "scripts/sdk.py", archive], check=True)
        subprocess.run(["tar", "xzf", archive], cwd=self.root, check=True)
        kit = ["api", "--workspace", "bloodsport"]
        names = {p["name"] for p in self.command(*kit)["packages"]}
        self.assertTrue({"gfx", "input", "bloodsport.audio"} <= names)
        self.assertIn("physics", names)
        self.assertNotIn("platform_native", names)
        api = self.command(*kit, "--package", "input", "--symbol", "input.decode")
        self.assertIn("Option<Event>", api["symbols"][0]["sig"])
        root = self.command("api", "--package", "platform_native")
        self.assertTrue(root["package"]["allow_ffi"])
        self.assertTrue(all(s["visibility"] == "pub" for s in root["symbols"]))

    def test_observable(self):
        cfg = self.command("new", "jobs", "--template", "observable")
        modules = self.command("api", "--workspace", "jobs")["packages"]
        self.assertEqual({mod["name"] for mod in modules}, {"bs_replay", "bs_inspector", "bs_dispatch"})
        self.command("run", "--project", "jobs", "--record", "record")
        record = json.loads((self.root / "record").read_text())
        self.validator("trace", "jobs").validate(record)
        streams = self.validator("observation", "jobs")
        for tick in record["ticks"]:
            for obs in tick["streams"]:
                streams.validate(obs)
        with self.assertRaises(ValidationError):
            streams.validate(dict(obs, stream="unknown"))
        commands = self.validator("inputs", "jobs")
        commands.validate(cfg["inputs"])
        with self.assertRaises(ValidationError):
            commands.validate([{"delays":[],"advance":-1}])
        request = self.validator("request", "jobs")
        request.validate(dict(start=1, snapshot=record["ticks"][0]["snapshot"],
                              previous=record["ticks"][0]["input_hash"],
                              commands=[json.dumps(cfg["inputs"][1])]))

    def test_browser(self):
        for app in ("physics", "graphics"):
            cfg = self.command("new", app, "--template", app)
            inputs = self.validator("inputs", app)
            inputs.validate(cfg["explorer"]["corpus"])
            with self.assertRaises(ValidationError):
                inputs.validate([dict(steps=10)])
            inspector = self.validator("inspector", app)
            inspector.validate(dict(op="set", revision=0, fields=dict(scale=.5)))
            inspector.validate(dict(op="reload", revision=1))
            with self.assertRaises(ValidationError):
                inspector.validate(dict(op="get", script="unused"))
            with self.assertRaises(ValidationError):
                inspector.validate(dict(op="set", revision=0, fields=dict(other=2)))
            content = self.validator("content", app)
            data = json.loads((self.root / app / "web/content.json").read_text())
            content.validate(data)
            with self.assertRaises(ValidationError):
                content.validate(dict(data, snapshot="wrong"))
            with self.assertRaises(ValidationError):
                inputs.validate([dict(steps=1, content=dict(data, fields={"scale":50}))])


if __name__ == "__main__":
    unittest.main()
