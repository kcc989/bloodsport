"""Replay one command tape on Linux and Chromium, preserving all stress cases."""
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from threading import Thread

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
WGPU = Path(os.environ["WGPU_HOME"]).resolve()
TICKS = [34, 44, 70, 97, 106]
MODES = ["cut", "fade", "plant", "limited"]
KEYS = bytes([1]*24+[0]*10+[2]*5+[0]*5+[2]*15+[1]*11+[3]*3+[0]*25+[4]*22)


def native():
    Path("web/keys.bin").write_bytes(KEYS)
    subprocess.run(["clang", "-O2", "-std=c23", "-Isdk/backends/gfx-wgpu",
                    "-Isdk/vendor/bloodshot/src/linux", "--embed-dir=sdk/backends/gfx-web",
                    "-I"+str(WGPU/"include"), "capture.c", "-L.", "-ltrace",
                    "-L"+str(WGPU/"lib"), "-lwgpu_native", "-o", "capture"], check=True)
    libs = [str(ROOT), str(WGPU/"lib"), os.getenv("LD_LIBRARY_PATH", "")]
    log = subprocess.check_output(["./capture", *map(str, TICKS)], timeout=120, text=True,
                                  env={**os.environ, "LD_LIBRARY_PATH": ":".join(libs)})
    print(log)
    return [float(line.split()[2]) for line in log.splitlines() if line.startswith("replay ")]


def metrics(traces):
    result = {}
    ref = traces[2]
    feet = ref[:, 8:].reshape(120, 2, 16)
    eligible = feet[:, :, 0] == 1
    beyond = feet[:, :, 10] > .00001
    assert (feet[:, :, 1][eligible] == 1).all()
    assert (ref[eligible.any(axis=1), 4] == 1).all()
    switches = np.where(np.diff(ref[:, 5]))[0]+1
    assert switches.tolist() == [24, 34, 39, 44, 59, 70, 97]
    assert ref[:, 1].max() > .2 and ref[70:97, 4].max() == 0
    for name, rows in zip(MODES, traces):
        assert np.isfinite(rows).all() and np.array_equal(rows[:, :6], ref[:, :6])
        f = rows[:, 8:].reshape(120, 2, 16)
        stats = result[name] = dict(peak_mm=round(float(rows[:, 7].max()*1000), 3),
                                   switch_mm=round(float(rows[switches, 7].max()*1000), 3),
                                   penetration_mm=max(0, round(float(-f[:, :, 11].min()*1000), 3)),
                                   net_visual_offset_mm=round(float(np.abs(rows[:, 6]).max()*1000), 3))
        if name == "cut":
            continue  # different FK samples, so different touchdown times
        assert np.array_equal(f[:, :, :7], feet[:, :, :7])
        delta = f[:, :, 7:10] - f[:, :, 3:6]
        for label, subset in (("reachable", ~beyond), ("unreachable", beyond), ("all", True)):
            samples = delta[eligible & subset].astype(float)
            assert len(samples)
            stats[label] = {"n": len(samples)}
            for axis, d in (("horizontal", samples[:, [0, 2]]), ("spatial", samples)):
                stats[label][axis+"_rms_mm"] = round(float(np.sqrt(np.mean(np.sum(d*d, axis=1)))*1000), 3)
    assert result["fade"]["switch_mm"] < result["cut"]["switch_mm"]*.25
    assert result["plant"]["reachable"]["spatial_rms_mm"] < 10
    assert result["plant"]["unreachable"]["spatial_rms_mm"] > 30
    assert result["limited"]["switch_mm"] < result["plant"]["switch_mm"]
    assert result["limited"]["peak_mm"] < result["plant"]["peak_mm"]
    assert result["limited"]["penetration_mm"] < 1
    assert result["limited"]["reachable"]["spatial_rms_mm"] < 30
    return result


def compare(page, traces, report):
    for m, name in enumerate(MODES):
        page.evaluate("m=>lab.draw(44,m)", m)
        packet = page.evaluate("lab.evidence()")
        report[name]["browser_ms"] = round(packet["elapsed"], 3)
        for key in ("trace", "palette"):
            peer = np.array(packet[key], "<f4")
            data = np.fromfile(f"{key}-{m}.bin", "<f4")
            assert np.isfinite(peer).all() and np.array_equal(data, peer), (name, key, np.max(np.abs(data-peer)))
        pixels = []
        worst = 0.0
        for tick in TICKS:
            raw = Path(f"frame-{m}-{tick}.rgba")
            a = Image.frombytes("RGBA", (512,512), raw.read_bytes()).convert("RGB")
            uri = page.evaluate("([t,m])=>lab.capture(t,m)", [tick,m])
            b = Image.open(BytesIO(base64.b64decode(uri.split(",")[1]))).convert("RGB")
            diff = int(np.abs(np.array(a, dtype=int)-np.array(b, dtype=int)).max())
            print(name, tick, diff)
            assert diff <= 1 and np.std(np.array(a)) > 15
            a.save(f"{name}-{tick}-native.png")
            b.save(f"{name}-{tick}-web.png")
            pixels.append(diff)
            cpu, gpu = [np.fromfile(f"{kind}-{m}-{tick}.bin","<f4").reshape(-1,4)[:, :3]
                        for kind in ("cpu","gpu")]
            web = np.array(page.evaluate("lab.xyz()"), "<f4").reshape(-1,3)
            assert cpu.shape == gpu.shape == web.shape == (3716,3)
            for actual in (gpu, web):
                delta = float(np.max(np.abs(actual-cpu)))
                assert delta < 1e-5, (name, tick, delta)
                worst = max(worst, delta)
                # Reverse the camera follow to compare with measured world-space points.
                for leg in range(2):
                    row = traces[m][tick]
                    j = 8 + leg*16
                    tip = actual[int(row[j+2])] + [0,0,row[2]]
                    assert np.max(np.abs(tip-row[j+7:j+10])) < 1e-5
        report[name]["max_skin_error_m"] = worst
        report[name]["peak_rgb8"] = pixels
    page.evaluate("lab.draw(12,3)")
    page.keyboard.press("Space")
    assert page.evaluate("lab.evidence().trace[12*40+4]") == 0
    page.click("#reset")
    assert np.array_equal(np.array(page.evaluate("lab.evidence().trace"), "<f4"), traces[3].flatten())
    for slow in (True,False):
        page.locator("#slow").set_checked(slow)
        page.evaluate("lab.draw(0,3)")
        page.click("#play")
        page.wait_for_function("Number(document.getElementById('tick').value)>=8")
        page.click("#play")
        assert page.locator("#play").inner_text() == "Play"
    page.locator("#slow").check()
    page.evaluate("lab.draw(44,3)")
    page.screenshot(path="footwork.png", full_page=True)
    page.evaluate("lab.close();lab.close()")
    assert page.evaluate("lab.released()")


times = native()
traces = [np.fromfile(f"trace-{m}.bin","<f4").reshape(120,40) for m in range(4)]
report = metrics(traces)
print(report)
for name, ms in zip(MODES, times, strict=True):
    report[name]["native_ms"] = ms
errors = []
handler = partial(SimpleHTTPRequestHandler, directory="web")
with ThreadingHTTPServer(("127.0.0.1",0), handler) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),args=[
            "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
            "--use-angle=vulkan","--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width":1120,"height":800})
        page.add_init_script("""{
          window.live={buffers:0,textures:0,devices:0};
          for (const [type,method,key,step] of [
            [GPUAdapter,"requestDevice","devices",1],[GPUDevice,"destroy","devices",-1],
            [GPUDevice,"createBuffer","buffers",1],[GPUBuffer,"destroy","buffers",-1],
            [GPUDevice,"createTexture","textures",1],[GPUTexture,"destroy","textures",-1]]) {
            const fn=type.prototype[method];
            type.prototype[method]=function(...args){
              const value=fn.apply(this,args); live[key]+=step; return value;
            };
          }
        }""")
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}")
        page.wait_for_function("window.lab || document.querySelector('#time').value.includes('Error')")
        assert not errors, errors
        compare(page,traces,report)
        assert not errors, errors
        assert page.evaluate("Object.values(live).every(v=>v===0)"), page.evaluate("live")
        version = browser.version
        browser.close()
    finally:
        server.shutdown()
lock = json.loads(Path("sdk/sdk.lock.json").read_text())
Path("report.json").write_text(json.dumps(dict(revision=lock["revision"], archive_sha256=lock["archive_sha256"], chromium=version,
    ticks=TICKS, modes=report),indent=2)+"\n")
