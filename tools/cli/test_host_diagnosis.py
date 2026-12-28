"""Opt-in real browser/native comparisons and MCP projection. See DIAGNOSE.md."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import debug_hosts

HERE = Path(__file__).resolve().parent
CLI = HERE / "bloodsport"


async def inspect_pair(folder):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=[
        "-B", str(HERE / "mcp_server.py"), "--trace", f"web={folder / 'baseline.json'}",
        "--trace", f"linux={folder / 'candidate.json'}", "--stream", "web=radius", "--stream", "linux=radius"])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            assert all(t.annotations.readOnlyHint for t in (await session.list_tools()).tools)
            caps = (await session.call_tool("capabilities", {})).structuredContent
            assert caps["cli"]["diagnose"]["hosts"]["max_inputs"] == 128
            assert str(folder) not in json.dumps(caps)
            for name, expected in (("web", 144), ("linux", 120)):
                args = dict(trace=name, stream="radius", start=2, count=1)
                data = (await session.call_tool("observations", args)).structuredContent
                assert abs(data["rows"][0]["value"] - expected) < .001
                assert (await session.call_tool("observations", dict(args, stream="x"))).isError


class Hosts(unittest.TestCase):
    def test_pointer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "demo"
            debug_hosts.run(CLI, root)
            saved = json.loads((root / "failure/checkpoint.json").read_bytes())
            for state in saved.values():
                self.assertEqual(state["frames"], 2)
                self.assertEqual(state["pointer"], [320, 230])
            asyncio.run(inspect_pair(root / "failure"))
            for value in ("frame=0.01", "x=-1", "radius=NaN", "radius=0.011"):
                cmd = [CLI, "diagnose", "baseline", "fixed", "--inputs", "commands.json",
                       "--select", "frame", "--select", "radius", "--tolerance", value, "--output", "bad"]
                p = subprocess.run(cmd, cwd=root, text=True, capture_output=True)
                self.assertEqual(p.returncode, 1)
                self.assertIn("tolerance", p.stderr)
                self.assertFalse((root / "bad").exists())

    def test_physics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = json.loads(subprocess.check_output([CLI, "new", "app", "--template", "physics"], cwd=root))
            (root / "hop.json").write_text(json.dumps(cfg["explorer"]["corpus"]))
            subprocess.run([CLI, "diagnose", "app", "app", "--inputs", "hop.json", "--output", "result",
                            "--select", "tick", "--select", "radius", "--select", "y",
                            "--tolerance", "radius=0.005", "--tolerance", "y=0.005", "--pixels"],
                           check=True, cwd=root)
            report = json.loads((root / "result/report.json").read_bytes())
            self.assertEqual(report["checkpoint"]["verified_suffix"], 3)
            self.assertEqual(report["surfaces"][0], [576, 220])
            self.assertTrue(report["match"])
            self.assertEqual(report["pixels"]["browser"]["index"], 2)


if __name__ == "__main__":
    unittest.main()
