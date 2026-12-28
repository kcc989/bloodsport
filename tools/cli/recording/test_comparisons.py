"""Black-box comparison checks. Run from tools/cli with python3 -m unittest recording.test_comparisons."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from . import timelines
from .observations import Observer

CLI = Path(__file__).resolve().parents[1]/"commands.py"


def cli_pair(a,b,start,count,frames,fields):
    command = [sys.executable,CLI,"inspect",a[0],"--timeline","--receipt",a[1],
               "--against",b[0],"--against-receipt",b[1],"--ticks",f"{start}:{start+count-1}"]
    if frames:
        command.append("--compare-frames")
    for field in fields:
        command.extend(["--select",field])
    out = subprocess.check_output(command,env=dict(os.environ,PATH=""),timeout=10)
    return json.loads(out)


async def transport(inputs, cases, field):
    flags = ["-B",str(CLI.with_name("mcp_server.py"))]
    for alias,(path,pin) in inputs.items():
        flags.extend(["--timeline",f"{alias}={path}","--receipt",f"{alias}={pin}","--stream",f"{alias}={field}"])
        if alias!="inspect_only":
            flags.extend(["--compare",alias])
            if alias!="scalar_only":
                flags.extend(["--compare-frames",alias])
    server = StdioServerParameters(command=sys.executable,args=flags,env={"PATH":""})
    async with stdio_client(server) as (reader,writer):
        async with ClientSession(reader,writer) as client:
            await client.initialize()
            tools = await client.list_tools()
            assert all(t.annotations.readOnlyHint for t in tools.tools)
            info = (await client.call_tool("capabilities",{})).structuredContent["timelines"]
            for a,b,start,count,frames in cases:
                params = dict(baseline=a,candidate=b,start=start,count=count,fields=[field],frames=frames)
                response = await client.call_tool("timeline_difference",params)
                expected = cli_pair(inputs[a],inputs[b],start,count,frames,[field])
                assert not response.isError and response.structuredContent==expected
                assert expected["baseline"]["receipt_sha256"]==inputs[a][1]
                assert expected["candidate"]["receipt_sha256"]==inputs[b][1]
                for hidden in ("actions_sha256","rgb_sha256","hidden",str(inputs[a][0])):
                    assert hidden not in str(response)
            if "inspect_only" in inputs:
                assert not info["inspect_only"]["compare"] and not info["scalar_only"]["compare_frames"]
                for change in [dict(candidate="inspect_only"),dict(candidate="scalar_only",frames=True),
                               dict(fields=["hidden"]),dict(candidate="../path"),dict(count=33),dict(fields=[])]:
                    denied = await client.call_tool("timeline_difference",dict(params,**change))
                    assert denied.isError


class Comparison(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inputs = {}

    def log(self,name,*,field=42,pixel=42,rate=20,schema="yard.1",tape="a",width=1):
        folder = self.root/name
        folder.mkdir()
        observer = Observer(schema, {"level":"integer","hidden":"boolean"},rate=rate,ticks=40,rgb=(width,1))
        for i in range(40):
            observer.sample(i,{"level":i+int(i==field),"hidden":name=="base"},
                            capture=lambda:bytes([int(i==pixel),0,0])*width)
        files = timelines.encode(observer.report(tape*64),"native","b"*64,"test")
        for key,value in files.items():
            (folder/key).write_bytes(value)
        item = self.inputs[name] = (folder,timelines.digest(files["timeline.json"]))
        return item

    def test_scopes(self):
        base = self.log("base")
        delta = self.log("delta",field=4,pixel=1)
        compare = lambda b,start=0,count=10,frames=True: cli_pair(base,b,start,count,frames,["level"])
        report = compare(delta)
        self.assertEqual(report["first_tick"],1)
        self.assertEqual(report["first_field"],dict(tick=4,before=4,after=5,field="level"))
        self.assertEqual(compare(delta,frames=False)["first_tick"],4)
        self.assertEqual(compare(delta,5)["status"],"match")
        self.assertEqual(compare(delta,28,13)["status"],"incomplete")
        self.assertEqual(compare(self.log("fixed"))["status"],"match")
        for reason,kw in (("action_tape",dict(tape="d")),("schema",dict(schema="yard.2")),
                          ("clock",dict(rate=30)),("frame_size",dict(width=2))):
            error = compare(self.log(reason,**kw))
            self.assertEqual(error["status"],"incompatible")
            self.assertEqual(error["reasons"],[reason])
            self.assertNotIn("first_tick",error)
        with self.assertRaises(ValueError):
            timelines.select(delta[0],base[1],["level"])

    def test_mcp(self):
        self.log("base")
        self.log("scalar_only",field=2)
        self.log("inspect_only")
        self.log("frame",pixel=0)
        self.log("other",tape="e")
        asyncio.run(transport(self.inputs,[("base","scalar_only",0,3,False),
                                           ("base","other",0,4,True),("base","frame",0,4,True)],"level"))
