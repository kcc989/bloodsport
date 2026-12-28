"""Run from tools/cli with python3 -m unittest recording.test_timelines."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from . import timelines
from .observations import Observer

CLI = Path(__file__).resolve().parents[1]/"bloodsport"


async def client_check(entries, swap=None):
    flags = ["-B",str(CLI.with_name("mcp_server.py"))]
    expected = {}
    for alias,root,pin,field in entries:
        flags.extend(["--timeline",f"{alias}={root}","--receipt",f"{alias}={pin}","--stream",f"{alias}={field}"])
        raw = subprocess.check_output([CLI,"inspect",root,"--timeline","--receipt",pin,
                                       "--select",field,"--ticks","0:2"])
        data = expected[alias] = json.loads(raw)
        assert data["receipt_sha256"]==pin and set(data["fields"])=={field}
        assert all(set(row["values"])=={field} for row in data["rows"])
        assert not any(text in str(data) for text in ("actions_sha256","rgb_sha256",str(root),"hidden"))
    server = StdioServerParameters(command=sys.executable,args=flags)
    async with stdio_client(server) as (read,write):
        async with ClientSession(read,write) as client:
            await client.initialize()
            tools = await client.list_tools()
            assert all(t.annotations.readOnlyHint for t in tools.tools)
            info = (await client.call_tool("capabilities",{})).structuredContent["timelines"]
            if swap:
                swap.write_text("unrelated private material")
            for alias,root,pin,field in entries:
                assert set(info[alias]["fields"])=={field} and str(root) not in str(info)
                args = dict(trace=alias, stream=field, start=0, count=3)
                result = (await client.call_tool("observations",args)).structuredContent
                want = expected[alias]
                assert result == dict(want,rows=[dict(tick=r["tick"],end_ns=r["end_ns"],value=r["values"][field])
                                                for r in want["rows"]])
                for change in (dict(trace="../escape"),dict(stream="hidden"),dict(count=33),dict(start=-1),
                               dict(stream="rgb_sha256"),dict(start=want["total"])):
                    refused = await client.call_tool("observations",dict(args,**change))
                    assert refused.isError and str(root) not in str(refused)
                print(alias,field,want["host"],want["total"],"verified")


class Timelines(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        observer = Observer("app.1",{"level":"integer","hidden":"boolean"},rate=60,ticks=40)
        for tick in range(40):
            observer.sample(tick,dict(level=tick,hidden=True))
        self.report = observer.report("1"*64)
        self.pin = self.write(self.report)

    def write(self, report):
        files = timelines.encode(report,"native","2"*64,"test-compiler")
        for name,data in files.items():
            (self.root/name).write_bytes(data)
        return timelines.digest(files["timeline.json"])

    def test_real_client(self):
        asyncio.run(client_check([("demo",self.root,self.pin,"level")],self.root/"observations.json"))

    def test_bounds_and_integrity(self):
        args = [CLI,"inspect",self.root,"--timeline","--receipt",self.pin]
        for flags in (["--ticks","0:1"],["--select","level","--ticks","0:32"],
                      ["--select","level","--ticks","39:40"],["--select","private","--ticks","2:2"]):
            result = subprocess.run([*args,*flags],capture_output=True)
            self.assertEqual(result.returncode,1)
            self.assertFalse(result.stdout)
        data = timelines.load(self.root,self.pin,["level"])
        self.assertEqual(len(timelines.window(data,0,32)["rows"]),32)
        with self.assertRaises(ValueError):
            timelines.load(self.root,"3"*64,["level"])
        receipt = self.root/"timeline.json"
        raw = receipt.read_bytes()
        receipt.write_bytes(raw.replace(b"2"*64,b"3"*64))
        with self.assertRaises(ValueError):
            timelines.load(self.root,self.pin,["level"])
        receipt.write_bytes(raw)
        path = self.root/"observations.json"
        path.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            timelines.load(self.root,self.pin,["level"])
        self.report["rows"][2]["end_ns"] = 1
        with self.assertRaises(ValueError):
            self.write(self.report)
        path.write_text(json.dumps(self.report))
        receipt.write_bytes(raw)
        meta = json.loads(raw)
        meta["observations_sha256"] = timelines.digest(path.read_bytes())
        receipt.write_text(json.dumps(meta))
        stale = timelines.digest(receipt.read_bytes())
        with self.assertRaises(ValueError):
            timelines.load(self.root,stale,["level"])
        moved = path.rename(self.root/"other")
        path.symlink_to(moved)
        with self.assertRaises(ValueError):
            timelines.load(self.root,stale,["level"])
