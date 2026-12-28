"""Exercise the rendered file as a local user, including route switching and export."""
import io
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave
from playwright.sync_api import sync_playwright

sys.dont_write_bytecode = True
from render import renderer, root
from blocks import check_blocks

app = Path(__file__).resolve().parent
with TemporaryDirectory() as tmp, sync_playwright() as runner:
    player = Path(tmp)/"walk.html"
    render = [sys.executable, app/"render.py", "--output", player]
    subprocess.run(render, check=True)
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=tmp)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            page.goto(f"http://127.0.0.1:{server.server_port}/walk.html")
        finally:
            server.shutdown()
    # The page is self-contained. All interactions run after server shutdown.
    page.wait_for_function("document.querySelector('audio').duration === 8")
    page.evaluate("document.querySelector('audio').play()")
    page.wait_for_function("document.querySelector('audio').currentTime > 0.2")
    lengths = []
    mixes = []
    for i,name in enumerate(["Direct", "Costly surface", "Barrier"]):
        button = page.get_by_role("button", name=name)
        button.click()
        page.wait_for_function("audio.readyState >= 2 && !audio.paused && audio.currentTime >= 0.2")
        assert button.get_attribute("aria-pressed") == "true"
        lengths.append(float(button.locator("strong").inner_text().split()[0]))
        with page.expect_download() as download:
            page.get_by_text("Save WAV").click()
        raw = download.value.path().read_bytes()
        with wave.open(io.BytesIO(raw)) as wav:
            assert (wav.getnframes(),wav.getnchannels(),wav.getframerate()) == (384000,2,48000)
            head = list(struct.iter_unpack("<hh",wav.readframes(48000)))
            wav.setpos(336000)
            tail = list(struct.iter_unpack("<hh",wav.readframes(48000)))
            assert sum(abs(l) for l,r in head) > sum(abs(r) for l,r in head)
            assert sum(abs(l) for l,r in tail) < sum(abs(r) for l,r in tail)
        mixes.append(raw)
    assert lengths[0] == 12 < lengths[1] < lengths[2] and len(set(mixes)) == 3
    page.wait_for_function("!$('controls').disabled")
    stats = page.evaluate("""()=>{
      let maxError=0;
      const mixes=data.scenes.map(scene=>{
        const start=performance.now();
        const mixed=mixer(scene.points,data.listener);
        const time=performance.now()-start;
        const reference=new Int16Array(decode(scene.wav).buffer,44);
        const samples=new Int16Array(mixed.buffer,44);
        for(let i=0;i<samples.length;i++)maxError=Math.max(maxError,Math.abs(reference[i]-samples[i]));
        return time;
      });
      const start=performance.now();
      for(let i=0;i<24;i++) mixer(current.points,[i%16,i%12]);
      return {maxError,mixes,meanMs:(performance.now()-start)/24};
    }""")
    print("WASM compared with native", stats)
    assert stats["maxError"] <= 1
    page.locator("svg").click(position={"x":40,"y":100})
    page.wait_for_function("audio.readyState>=2 && !audio.paused && audio.currentTime>=.2")
    assert page.evaluate("$('x').valueAsNumber<2 && $('status').textContent.includes('WASM')")
    with page.expect_download() as download:
        page.get_by_text("Save WAV").click()
    assert download.value.path().read_bytes() not in mixes
    page.get_by_label("Reverse route").check()
    page.wait_for_function("audio.readyState>=2 && !audio.paused && audio.currentTime>=.2")
    assert page.evaluate("path[0][0]===14 && path.at(-1)[0]===2")
    page.evaluate("audio.pause(); audio.currentTime=4")
    page.wait_for_function("Math.abs(Number(dot.transform.baseVal.getItem(0).matrix.e)-8)<0.4")
    check_blocks(page)
    page.set_viewport_size({"width":375,"height":800})
    assert page.evaluate("document.body.scrollWidth<=375")
    assert not errors, errors
    browser.close()
    wav = Path(tmp)/"source.wav"
    wav.write_bytes(mixes[0])
    subprocess.run(render + ["--input",wav,"--listener","7","3","--echo","0"],check=True)
    print("Playback, route selection, seeking, stereo export and WAV input passed")

# Two full handle-pool lengths with one-frame input, including replacements.
render = renderer(root / "target/soundwalk.so")
buf = io.BytesIO()
with wave.open(buf,"wb") as f:
    f.setparams((1,2,48000,0,"NONE",""))
    f.writeframes(b"\x00\x10")
data = buf.getvalue()
cfg = (c.c_float*8)(2,4,14,4,5,6,8,0.16)
meta = (c.c_float*65)()
out = (c.c_float*2)()
for i in range(128):
    assert render(data,len(data),cfg,8,i%3,meta,65,out,2) == 1
print("128 independent renders and mesh disposal passed")
