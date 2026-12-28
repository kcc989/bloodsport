"""Exercise the real client transport against a Blood-produced trace."""
import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent


async def check(folder):
    source = folder / "source"
    changed = folder / "changed"
    subprocess.run([HERE / "bloodsport", "run", "--example", "dispatch", "--record", source],
                   stdout=subprocess.DEVNULL, check=True)
    data = json.loads(source.read_text())
    data["ticks"][2]["state_hash"]["lo"] ^= 1
    data["ticks"][0]["snapshot"]["payload"] = "private-snapshot"
    data["ticks"][0]["streams"][0]["extra"] = "private-field"
    changed.write_text(json.dumps(data))
    evidence = HERE / "evidence/draw"
    parameters = StdioServerParameters(command=sys.executable, args=[
        "-B", str(HERE / "mcp_server.py"), "--trace", f"a={source}", "--trace", f"b={changed}",
        "--stream", "b=queue.pending", "--capture", f"draw={evidence}",
        "--capture", f"hidden={evidence}", "--preview", "draw",
    ])
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as client:
            hello = await client.initialize()
            assert hello.serverInfo.name == "bloodsport-recordings"
            listing = await client.list_tools()
            assert len(listing.tools) == 5
            assert all(t.annotations.readOnlyHint for t in listing.tools)
            info = (await client.call_tool("capabilities", {})).structuredContent
            assert info["traces"]["a"]["streams"] == []
            assert "dispatch" in info["cli"]["examples"]
            assert str(folder) not in str(info)
            # Files cannot be swapped out under a running server.
            changed.write_text("changed after startup")
            rows = await client.call_tool("observations", dict(trace="b", stream="queue.pending"))
            assert [r["value"] for r in rows.structuredContent["rows"]] == [2, 1, 2, 0]
            assert "private-" not in str(rows)
            diff = await client.call_tool("replay_difference", dict(baseline="a", candidate="b"))
            assert diff.structuredContent == dict(match=False, field="state", tick=2)
            frame = await client.call_tool("frame", dict(capture="draw", index=0))
            assert frame.structuredContent["unique"] == 2
            assert frame.structuredContent["size"] == [640, 400]
            png = await client.call_tool("thumbnail", dict(capture="draw", index=1))
            assert png.content[0].mimeType == "image/png"
            for tool, params in [
                ("thumbnail", dict(capture="hidden", index=0)),
                ("observations", dict(trace="a", stream="queue.pending")),
                ("observations", dict(trace="b", stream="queue.pending", count=101)),
                ("frame", dict(capture="../source", index=0)),
                ("frame", dict(capture="draw", index=-1)),
            ]:
                result = await client.call_tool(tool, params)
                assert result.isError and str(folder) not in str(result)
            print(hello.protocolVersion, "five read-only tools verified")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(check(Path(tmp)))
