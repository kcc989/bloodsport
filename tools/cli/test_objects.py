"""Capture genuine native and browser frames and read object projections over stdio MCP."""
import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

import failure_pixels
import mcp_server
import public_objects

HERE = Path(__file__).resolve().parent
CLI = HERE / "bloodsport"
APP = HERE / "object_example"
SUITE = APP / "suite.json"
SHAPE = dict(op="object", name="shape", tick=1)
COMPACT = dict(op="tune", preset="compact", after=0)


def setUpModule():
    failure_pixels.program()  # The player has a time limit, so build its image program first.


class Objects(unittest.TestCase):
    def cli(self, *args, commands=(), fail=False):
        proc = subprocess.run([CLI, *args], cwd=self.root, text=True, capture_output=True,
                              input="".join(json.dumps(command)+"\n" for command in commands), timeout=100)
        self.assertEqual(proc.returncode, int(fail), proc.stderr)
        return proc.stderr if fail else proc.stdout

    async def client(self):
        config = StdioServerParameters(command=sys.executable, args=[
            "-B", str(HERE / "mcp_server.py"), "--session", f"run={self.root/'native'}",
            "--object", "run=shape", "--stream", "run=shape.scale", "--stream", "run=shape.radius"])
        async with stdio_client(config) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                tools = (await client.list_tools()).tools
                self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
                info = (await client.call_tool("capabilities", {})).structuredContent
                self.assertEqual(info["sessions"]["run"]["objects"], ["shape"])
                query = dict(session="run", name="shape", tick=1)
                result = (await client.call_tool("public_snapshot", query)).structuredContent
                self.assertEqual(result["fields"], {"shape.scale": .5, "shape.radius": 72})
                self.assertNotIn("cursor", str(result))
                self.assertNotIn("payload", str(result))
                for other in (dict(query, name="cursor"), dict(query, tick=-1)):
                    self.assertTrue((await client.call_tool("public_snapshot", other)).isError)

    def test_session(self):
        temp = tempfile.TemporaryDirectory(prefix="pointer app ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cli("new", "app", "--template", "graphics")
        base = ("record", "--suite", SUITE, "--adapter")
        for backend in ("native", "web"):
            self.cli("build", "--project", "app", "--target", backend, "--output", backend+"-build")
            output = self.cli(*base, APP/backend, "--allow-tuning", "--output", backend,
                              commands=[dict(input="left"), COMPACT, dict(input="right"), SHAPE,
                                        dict(op="tune", preset="full", after=2)])
            messages = list(map(json.loads, output.splitlines()))
            obj = messages[4]
            self.assertEqual(obj["fields"], {"shape.scale": .5, "shape.radius": 72})
            self.assertEqual(messages[-1]["assertions"], 6)
            path = self.root / backend
            self.assertEqual(hashlib.sha256((path/"0001.png").read_bytes()).hexdigest(), obj["frame_sha256"])
            self.assertEqual(len({Image.open(p).convert("RGBA").tobytes() for p in path.glob("*.png")}), 4)
            saved = json.loads(self.cli("inspect", path/"trace.json", "--object", "shape", "--ticks", "1:1"))
            self.assertEqual(saved, {k:v for k,v in obj.items() if k not in ("event", "frame_sha256")})
        for a, b in (("native","web"), ("web","native")):
            request = ("replay", self.root/a/"trace.json", "--adapter", APP/b)
            self.assertIn("--allow-tuning", self.cli(*request, fail=True))
            self.assertIn("verified 4 ticks", self.cli(*request, "--allow-tuning"))
        path = self.root / "native"
        with self.assertRaises(ValueError):
            mcp_server.session_view(path, False, {"shape.radius"}, ["shape"])
        asyncio.run(self.client())
        for i, (request, flags) in enumerate([(COMPACT, []), (dict(input="compact"), ["--allow-tuning"]),
                         (dict(COMPACT, after=1), ["--allow-tuning"]), (dict(COMPACT, value=9), ["--allow-tuning"])]):
            self.cli(*base, APP/"native", *flags, "--output", f"bad{i}",
                     commands=[dict(input="left"), request], fail=True)
            self.assertFalse((self.root/f"bad{i}"/"0001.png").exists())
        wrong = json.loads(SUITE.read_bytes())
        wrong["trace_schema"]["presets"]["compact"]["value"] = .75
        (self.root/"bad.json").write_text(json.dumps(wrong))
        self.cli("record", "--suite", "bad.json", "--adapter", APP/"native", "--allow-tuning",
                 "--output", "unconfirmed", commands=[dict(input="left"), COMPACT, dict(input="right")], fail=True)
        failed = json.loads((self.root/"unconfirmed/checks.json").read_bytes())
        self.assertFalse(failed["assertions"][-1]["pass"])
        self.assertEqual(len(failed["screenshots_sha256"]), 2)
        data = json.loads((path/"trace.json").read_bytes())
        data["trace_schema"]["objects"]["shape"].append("cursor.x")
        (path/"changed.json").write_text(json.dumps(data))
        self.assertIn("schema receipt", self.cli("inspect", path/"changed.json", "--object", "shape", fail=True))

    def test_schema(self):
        for fields in (["missing"], ["shape.scale"]*2, [], ["shape.scale"]*17):
            config = json.loads(SUITE.read_bytes())
            config["trace_schema"]["objects"]["shape"] = fields
            with self.assertRaises(ValueError):
                public_objects.registration(config["trace_schema"], config["record_actions"])


if __name__ == "__main__":
    unittest.main()
