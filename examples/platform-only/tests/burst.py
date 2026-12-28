"""Compare a synthetic SDL/Chromium burst. No physical input or GPU required."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from math import ceil
import os
from pathlib import Path
import shutil
import struct
import subprocess as sp
from tempfile import TemporaryDirectory
from threading import Thread
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
COUNT = 2048*5+5


def build(*command):
    sp.run(command, cwd=ROOT, check=True)


def trace(exe):
    raw = sp.check_output([exe],env={**os.environ,"SDL_VIDEODRIVER":"dummy"})
    delays = []
    data = bytearray(struct.pack("<4sIII",b"BSIR",65536,COUNT,0))
    for line in raw.splitlines():
        stamp,delay,tag,a,b,device = map(int,line.split())
        delays.append(delay/1e6)
        data += struct.pack("<QQIIii",stamp,device,1,tag,a,b)
    report("SDL",delays)
    return bytes(data)


def report(host,delays):
    assert len(delays)==COUNT and min(delays)>=0
    ordered=sorted(delays)
    print(host,"queue ms",*(f"p{q}={ordered[ceil(q*COUNT/100)-1]:.3f}" for q in [50,95,99,100]))


def decode(data):
    assert struct.unpack_from("<4sIII",data)==(b"BSIR",65536,COUNT,0)
    records=list(struct.iter_unpack("<QQIIii",data[16:]))
    assert len(records)==COUNT
    assert all(a[0]<=b[0] for a,b in zip(records,records[1:]))
    return [row[1:] for row in records]


def replay(cli,data):
    result = sp.check_output([cli,"--samples"],input=data).decode()
    assert "Events 10245 · Presses 2 · Releases 2" in result,result
    assert "Moves 4096 · Delta 2048,-8192 · Axis reports 2048 · Range -32767..32767" in result,result


with TemporaryDirectory() as tmp:
    root=Path(tmp)
    public=root/"public"
    public.mkdir()
    (public/"index.html").write_text('<canvas tabindex="0"></canvas>')
    shutil.copy(ROOT/"backends/platform-web/host.js",public)
    build(os.environ.get("CC","clang"),"-O2","-std=c11","-Wall","-Wextra","-Werror",
          "examples/platform-only/tests/burst.c","-lSDL2","-o",root/"burst")
    build("blood","build","input_playback.main","-o",root/"replay")
    build("blood","build","platform_web","--emit","cdylib","--target",
          "wasm32-unknown-unknown","-o",public/"probe.wasm")
    native=trace(root/"burst")
    replay(root/"replay",native)
    with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=public)) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda error: errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{server.server_port}")
        code=Path(__file__).with_name("burst.js").read_text()
        for budget in (1,64):
            result=page.evaluate(code,dict(budget=budget,native=base64.b64encode(native).decode()))
            assert not errors,errors
            web=base64.b64decode(result["data"])
            assert decode(native)==decode(web)
            replay(root/"replay",web)
            print(f"Chromium batch={budget}, peak={result['peak']}, full={result['full']}, {result['ms']:.3f} ms dispatch+drain")
            report("Chromium",result["delays"])
        browser.close()
        server.shutdown()
    print("FIFO payloads identical across clocks. Both recordings replayed on both targets.")
