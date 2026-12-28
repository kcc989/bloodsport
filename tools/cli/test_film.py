"""Opt-in actual native and Chromium solver recordings with read-only MCP discovery."""
import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_server import session_view

HERE = Path(__file__).resolve().parent
CLI = HERE / "bloodsport"
NATIVE = HERE / "players/terrain-native"
WEB = HERE / "players/terrain-web"
SUITE = WEB.with_suffix(".json")


async def discover(root):
    spec = StdioServerParameters(command=sys.executable, args=[
        "-B", str(HERE / "mcp_server.py"), "--session", f"left={root / 'native'}",
        "--session", f"right={root / 'web'}", "--session", f"failed={root / 'bad'}",
        "--preview", "right", "--stream", "left=pose.y"])
    async with stdio_client(spec) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()
            assert all(t.annotations.readOnlyHint for t in (await client.list_tools()).tools)
            info = (await client.call_tool("capabilities", {})).structuredContent
            assert str(root) not in str(info) and "private-check" not in str(info)
            assert info["sessions"]["failed"]["failed_ticks"] == [0]
            assert info["sessions"]["right"]["unique"] == 30
            assert info["traces"]["left"]["streams"] == ["pose.y"]
            assert info["traces"]["right"]["streams"] == []
            match = await client.call_tool("replay_difference", dict(baseline="left", candidate="right"))
            assert match.structuredContent == dict(match=True, ticks=30)
            values = await client.call_tool("observations", dict(trace="left", stream="pose.y"))
            assert values.structuredContent["total"] == 30
            denied = await client.call_tool("observations", dict(trace="left", stream="pose.x"))
            assert denied.isError
            hidden = await client.call_tool("thumbnail", dict(capture="left", index=2))
            assert hidden.isError
            preview = await client.call_tool("thumbnail", dict(capture="right", index=2))
            assert preview.content[0].mimeType == "image/png"
            result = await client.call_tool("frame", dict(capture="failed", index=0))
            assert result.structuredContent["failed"] is True


class Film(unittest.TestCase):
    def test_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def cli(*args, status=0, script=""):
                p = subprocess.run([CLI, *args], cwd=root, text=True, timeout=100,
                                   input=script, capture_output=True)
                self.assertEqual(p.returncode, status, p.stderr)
                return p.stdout

            for name, adapter, cross in [("native", NATIVE, WEB), ("web", WEB, NATIVE)]:
                output = root / name
                response = cli("record", "--adapter", adapter, "--suite", SUITE,
                               "--fps", "30", "--frames", "30", "--output", name)
                summary = json.loads(response.splitlines()[-1])
                meta = json.loads((output / "sequence.json").read_text())
                self.assertEqual(summary["sequence"]["distinct_frames"], 30)
                self.assertEqual(meta["trace_sha256"], hashlib.sha256((output / "trace.json").read_bytes()).hexdigest())
                last = late = 0
                seen = set()
                for i, row in enumerate(meta["frames"]):
                    self.assertLessEqual(last, row["start_ns"])
                    self.assertLess(row["start_ns"], row["received_ns"])
                    last = row["received_ns"]
                    late += last > (i+1)*10**9 // 30
                    with Image.open(output / f"{i:04d}.png") as image:
                        digest = hashlib.sha256(image.convert("RGBA").tobytes()).hexdigest()
                        self.assertEqual(digest, row["rgba_sha256"])
                        seen.add(digest)
                self.assertEqual(len(seen), 30)
                self.assertEqual(meta["late_frames"], late)
                self.assertEqual(meta["all_slots_met"], late == 0)
                self.assertAlmostEqual(meta["distinct_per_second"], 30e9/max(10**9, last))
                trace = output / "trace.json"
                self.assertIn("verified 30", cli("replay", trace, "--adapter", cross))
                self.assertEqual(json.loads(cli("inspect", trace, "--snapshot", "29"))["schema"],
                                 "terrain.contacts.v2")
            args = ["manifolds", "native/trace.json", "web/trace.json", "--graph", "terrain.bpsc",
                    "--atol", "0", "--pose-atol"]
            self.assertTrue(json.loads(cli(*args, "0", "--output", "exact"))["exact"])
            trace = json.loads((root / "web/trace.json").read_text())
            sample = next(s for s in trace["ticks"][4]["streams"] if s["stream"] == "pose.x")
            sample["value"] += .002
            (root / "changed.json").write_text(json.dumps(trace))
            args[2] = "changed.json"
            report = json.loads(cli(*args, "0.001", "--output", "strict", status=1))
            self.assertEqual(report["first_failure"], 4)
            self.assertIn("pose.x", (root / "strict/timeline.html").read_text())
            self.assertFalse(json.loads(cli(*args, "0.003", "--output", "near"))["exact"])
            cli("record", "--adapter", NATIVE, "--suite", SUITE, "--output", "bad", status=1,
                script='{"input":"observe","expect":[{"stream":"contact.count","values":[1]}]}\n')
            check = root / "bad/checks.json"
            check.write_text(json.dumps(dict(json.loads(check.read_text()), ignored="private-check")))
            asyncio.run(discover(root))
            frame = root / "bad/0000.png"
            frame.rename(root / "old.png")
            frame.symlink_to(root / "old.png")
            with self.assertRaisesRegex(ValueError, "local PNG"):
                session_view(root / "bad", True, set())
            cli("record", "--adapter", NATIVE, "--suite", SUITE, "--output", "over",
                "--fps", "60", "--frames", "65", status=1)
            self.assertFalse((root / "over").exists())
            early = cli("record", "--adapter", NATIVE, "--suite", SUITE, "--output", "short",
                        "--fps", "60", "--frames", "5", "--require-cadence", "--breakpoint",
                        '{"stream":"sim.frame","values":[2]}', status=1)
            summary = json.loads(early.splitlines()[-1])
            self.assertEqual(summary["inputs"], 2)
            self.assertFalse(summary["sequence"]["all_slots_met"])


if __name__ == "__main__":
    unittest.main()
