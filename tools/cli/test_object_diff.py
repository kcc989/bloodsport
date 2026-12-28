"""Cross-host object lifecycle, PNG linkage and read-only MCP comparisons."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from test_objects import APP, HERE, setUpModule
import test_objects
import public_objects

DIFF = dict(op="diff", name="selection", component="appearance", before=0, after=1,
            properties=["shape.radius"], generation=1)
COMPACT = dict(op="tune", preset="compact", after=0, generation=1)
SCRIPT = [dict(input="left"), COMPACT, DIFF, dict(input="clear"), dict(input="right"),
          dict(op="diff", name="selection", before=0, after=3)]


class Changes(unittest.TestCase):
    cli = test_objects.Objects.cli

    async def mcp(self, expected):
        flags = [flag for field in ("selection.id", "shape.radius", "shape.scale", "cursor.x")
                 for flag in ("--stream", f"lab={field}")]
        config = StdioServerParameters(command=sys.executable, args=[
            "-B", str(HERE/"mcp_server.py"), "--session", f"lab={self.root/'native'}",
            "--object", "lab=selection", *flags])
        async with stdio_client(config) as pipes:
            async with ClientSession(*pipes) as client:
                await client.initialize()
                query = dict(DIFF, session="lab")
                query.pop("op")
                response = await client.call_tool("object_diff", query)
                self.assertEqual(response.structuredContent, expected)
                for patch in (dict(properties=["host.frame"]), dict(properties=["cursor.x"]),
                              dict(generation=2), dict(after=3), dict(after=99)):
                    result = await client.call_tool("object_diff", dict(query, **patch))
                    self.assertTrue(result.isError)
                    self.assertNotIn("payload", str(result))

    def test_changes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cli("new", "app", "--template", "graphics")
        base = ("record", "--suite", APP/"selection.json", "--allow-tuning", "--adapter")
        for host in ("native", "web"):
            self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
            out = self.cli(*base, APP/("selection-"+host), "--output", host, commands=SCRIPT)
            events = [json.loads(line) for line in out.splitlines()]
            trace = self.root/host/"trace.json"
            diff = ("inspect", trace, "--object", "selection", "--diff", "--ticks")
            result = json.loads(self.cli(*diff, "0:1", "--component", "appearance", "--select",
                                         "shape.radius", "--generation", "1"))
            self.assertEqual(dict(result, event="diff"), events[3])
            self.assertEqual(result["changes"], {"shape.radius": {"before": 144, "after": 72}})
            self.assertNotIn("shape.scale", str(result))
            self.assertEqual(hashlib.sha256((self.root/host/"0001.png").read_bytes()).hexdigest(),
                             result["after"]["frame_sha256"])
            self.assertNotEqual(result["before"]["rgba_sha256"], result["after"]["rgba_sha256"])
            absent = json.loads(self.cli("inspect", trace, "--object", "selection", "--ticks", "2:2"))
            self.assertEqual(absent["fields"], {"selection.id": 0})
            for interval, lifecycle in [("1:2", "deleted"), ("2:3", "created"), ("0:3", "recreated")]:
                change = json.loads(self.cli(*diff, interval))
                self.assertEqual((change["identity"], change["changes"]), (lifecycle, {}))
            self.assertEqual(events[-2], dict(change, event="diff"))
            self.assertIn("stale", self.cli(*diff, "0:3", "--generation", "1", fail=True))
            self.assertIn("public properties", self.cli(*diff, "0:1", "--select", "host.frame", fail=True))
            if host == "native":
                asyncio.run(self.mcp(result))
        for a, b in (("native", "web"), ("web", "native")):
            out = self.cli("replay", self.root/a/"trace.json", "--adapter", APP/("selection-"+b), "--allow-tuning")
            self.assertIn("verified 4 ticks", out)
        path = self.root/"native"
        stale = json.loads((path/"trace.json").read_bytes())
        next(x for x in stale["ticks"][3]["streams"] if x["stream"] == "selection.id")["value"] = 1
        with self.assertRaisesRegex(ValueError, "reused"):
            public_objects.history(stale, "selection")
        for index in (2, 3):
            commands = [c for c in SCRIPT if "input" in c or c["op"] == "tune"][:index+1]
            commands.append(dict(COMPACT, after=index))
            error = self.cli(*base, APP/"selection-native", "--output", f"stale{index}", commands=commands, fail=True)
            self.assertIn("stale or absent", error)
            self.assertFalse((self.root/f"stale{index}"/f"{index+1:04d}.png").exists())
        (path/"0001.png").write_bytes((path/"0000.png").read_bytes())
        error = self.cli("inspect", path/"trace.json", "--object", "selection", "--diff", "--ticks", "0:1", fail=True)
        self.assertIn("digest mismatch", error)


if __name__ == "__main__":
    unittest.main()
