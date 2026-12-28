"""Serve only executable code. Feed the same private fixture to both clients."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from hashlib import sha256
import json
import shutil
import tempfile
import subprocess
import sys

from playwright.sync_api import sync_playwright

work, source = map(Path, sys.argv[1:])
scratch = tempfile.TemporaryDirectory()
assets = Path(scratch.name)
for name in ("manifest.json", "mesh.bmas", "clip.bmas"):
    shutil.copyfile(source / name, assets / name)
    (assets / name).chmod(0o444)
expected = "10280 vertices · 17 joints · 18 tracks"
files = [assets / name for name in ("manifest.json", "mesh.bmas", "clip.bmas")]


digest = sha256(files[0].read_bytes()).hexdigest()


def native(restart=False, error=None, pin="", directory=assets):
    run = subprocess.run([work / "reader"], cwd=directory, input="restart" if restart else pin,
                         capture_output=True, text=True, timeout=15)
    if error:
        assert run.returncode and run.stdout.strip() == f"Load failed ({error})", run
    else:
        assert run.returncode == 0, run
        prefix = "Cancelled and restarted\n" if restart else "Reused 65536 prefix bytes\n" if pin.startswith("resume:") else ""
        assert run.stdout.strip() == prefix + expected
    print("Native", run.stdout.strip())


native()
native(restart=True)
native(pin=digest)
native(pin="resume:"+digest)
native(pin="0"*64, error=-14)
native(pin="malformed", error=-14)
handler = partial(SimpleHTTPRequestHandler, directory=str(work / "public"))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as http, sync_playwright() as p:
    Thread(target=http.serve_forever, daemon=True).start()
    render = os.getenv("COOKED_RENDER") == "1"
    flags = ["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
             "--use-angle=vulkan", "--enable-unsafe-swiftshader"] if render else []
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), args=flags)
    page = browser.new_page()
    page.set_default_timeout(8000)
    errors, requests = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda msg: print(msg.text) if msg.type == "error" else None)
    page.on("request", lambda req: requests.append(req.url))
    origin = f"http://127.0.0.1:{http.server_port}/"
    if not render:
        page.add_init_script("Object.defineProperty(navigator,'gpu',{value:undefined})")
    if render:
        page.add_init_script("""window.picks=0; window.showDirectoryPicker=async () => {
          picks++; return window.dir;
        };""")
    page.goto(origin)
    field = page.locator("#files")

    def select(paths=files):
        field.set_input_files([])
        field.set_input_files(paths)
        page.get_by_text("Ready", exact=True).wait_for()

    def expect(message):
        page.get_by_text(message, exact=True).wait_for()
        print("Chromium", browser.version, message)

    select()
    pin = page.locator("#pin")
    for invalid, message in [("bad","Invalid manifest digest"), ("0"*64,"Manifest mismatch")]:
        pin.fill(invalid)
        page.locator("#load").click()
        expect(message)
        assert page.locator("progress").evaluate("p=>p.value===0")
    pin.fill(digest)
    page.evaluate("""() => {
        const slice = File.prototype.slice;
        window.starts = [];
        File.prototype.slice = function(...args) {
            if (this.name === "mesh.bmas") starts.push(args[0]);
            return slice.apply(this,args);
        };
    }""")
    def interrupt():
        # React to the first progress update in the same task. No mock reader.
        page.evaluate("""() => {
            const progress = document.querySelector("progress");
            const observer = new MutationObserver(() => {
                if (progress.value > 0) {
                    observer.disconnect();
                    document.querySelector("#cancel").click();
                }
            });
            observer.observe(progress, {attributes:true});
        }""")
        page.locator("#load").click()
        expect("Cancelled")
        assert page.locator("progress").evaluate("p => p.value === 65536 && p.value < p.max")
        page.evaluate("starts.length=0")

    interrupt()
    assert not page.locator("#cached").text_content()
    page.locator("#reuse").check()
    interrupt()
    expect("Retained 65536 unverified prefix bytes")
    page.get_by_role("button", name="Restart").click()
    expect(expected)
    assert page.locator("progress").evaluate("p => p.value === p.max")
    expect("Reused 65536 prefix bytes")
    assert page.evaluate("starts[0]") == 65536
    page.locator("#reuse").uncheck()
    if render:
        from base64 import b64decode
        from io import BytesIO
        from PIL import Image, ImageChops

        canvas = page.locator("canvas")
        canvas.wait_for()
        assert "WebGPU" in page.locator("#device").text_content()

        def capture():
            encoded = canvas.evaluate("c => c.toDataURL().split(',')[1]")
            image = Image.open(BytesIO(b64decode(encoded))).convert("RGB")
            assert len(image.getcolors(1000000)) > 30
            return image

        def motion():
            first = capture()
            for _ in range(3):
                page.wait_for_timeout(300)
                delta = ImageChops.difference(first, capture()).convert("L").histogram()
                if sum(delta[16:]) > 300:
                    print("WebGPU moving pixels", sum(delta[16:]))
                    return
            raise AssertionError("Stationary canvas")

        page.wait_for_function("Number(document.querySelector('canvas').dataset.frames) > 3")
        motion()
        page.get_by_role("button", name="Pause").click()
        frozen = canvas.get_attribute("data-tick")
        page.wait_for_timeout(200)
        assert canvas.get_attribute("data-tick") == frozen
        ys, images = [], []
        for tick in [0,60,120,180,60]:
            page.locator("#seek").evaluate("""(el,n) => {
              el.value = n;
              el.dispatchEvent(new Event("input"));
            }""", tick)
            page.wait_for_function("n => Number(document.querySelector('canvas').dataset.tick)===n", arg=tick)
            ys.append(float(canvas.get_attribute("data-y")))
            images.append(capture().tobytes())
        assert images[1] == images[4] and images[1] != images[3]
        native_y = json.loads((work / "phases.json").read_text())
        delta = max(abs(a-b) for a,b in zip(ys,native_y,strict=True))
        print("Native / browser vertex 2560 Y", native_y, ys, "max difference", delta)
        assert delta < 1e-5
        page.screenshot(path=str(work / "web-quarter.png"),full_page=True)
        page.get_by_role("button", name="Resume").click()
        motion()
        page.get_by_role("button", name="Replay clip").click()
        # Cancel a second load after several frames while the old mesh draws.
        page.evaluate("""() => {
            const canvas = document.querySelector("canvas");
            const start = Number(canvas.dataset.frames);
            const progress = document.querySelector("progress");
            const observer = new MutationObserver(() => {
                if (progress.value > 0 && progress.value < progress.max &&
                    Number(canvas.dataset.frames) >= start+4) {
                    observer.disconnect();
                    document.querySelector("#cancel").click();
                }
            });
            observer.observe(progress, {attributes:true});
            document.querySelector("#load").click();
        }""")
        expect("Cancelled")
        motion()
        page.locator("#load").click()
        expect("Unchanged")
        # Use actual origin-private files. Simulate only directory selection,
        # keeping the user's filesystem and the system picker out of the test.
        pin.fill("")
        page.evaluate("""async () => {
          window.dir = await navigator.storage.getDirectory();
          window.stage = async (items) => {
            for (const item of items) {
              const handle = await dir.getFileHandle(item.name,{create:true});
              const writer = await handle.createWritable();
              await writer.write(item);
              await writer.close();
            }
          };
          window.original = Array.from(document.querySelector("#files").files);
          await stage(original);
        }""")
        select([work / "variant" / f.name for f in files])
        page.evaluate('window.variant = Array.from(document.querySelector("#files").files)')
        page.locator("#folder").click()
        page.get_by_text("Folder selected",exact=False).wait_for()
        def quarter():
            page.locator("#seek").evaluate("""el => {
              el.value = 60;
              el.dispatchEvent(new Event("input"));
            }""")
            page.wait_for_function("document.querySelector('canvas').dataset.tick==='60'")
            return capture()

        before = quarter()
        trace = [int(canvas.get_attribute("data-revision"))]

        def stats():
            return json.loads(page.locator("#timing").get_attribute("data-stats"))

        def poll(message, drift=False):
            page.locator("#load").click()
            if drift:
                page.wait_for_function("document.querySelector('progress').value>0")
                page.evaluate("stage([variant[0]])")
            expect(message)
            print("Browser timing",message,stats())
            trace.append(int(canvas.get_attribute("data-revision")))
            if message != expected:
                assert capture().tobytes() == before.tobytes()

        burst = page.locator("#burst")
        for _ in range(3):
            burst.uncheck()
            poll("Unchanged")
            assert not stats()["reuse"] and stats()["pulls"]==19
            burst.check()
            poll("Unchanged")
            assert stats()["reuse"] and stats()["upload"]==0 and stats()["pulls"]==19
        page.evaluate("stage([variant[1]])")
        poll("Content mismatch")
        assert stats()["reuse"] and stats()["upload"]==0
        page.evaluate("stage([original[1]])")
        poll("Source changed", True)
        assert stats()["reuse"] and stats()["upload"]==0
        burst.uncheck()
        page.evaluate("stage([variant[1]])")
        poll("Content mismatch")
        page.evaluate("stage([variant[2]])")
        interrupt()
        trace.append(int(canvas.get_attribute("data-revision")))
        assert capture().tobytes() == before.tobytes()
        def replacement(restore):
            edited = page.evaluate("""async restore => {
              await stage(restore ? original : [variant[2]]); return performance.now();
            }""", restore)
            page.wait_for_timeout(50)
            poll(expected)
            wait = stats()["start"]-edited
            assert wait >= 50 and not stats()["reuse"]
            page.wait_for_function("""() => {
              const data = document.querySelector("canvas").dataset;
              return JSON.parse(data.submitted).revision===data.revision;
            }""")
            submit = json.loads(canvas.get_attribute("data-submitted"))["ms"]
            print("Browser budget",stats()["budget"],"poll wait",wait,"edit to submit",wait+submit)
            return quarter()
        burst.check()
        after = replacement(False)
        changed = sum(ImageChops.difference(before,after).convert("L").histogram()[16:])
        print("WebGPU replacement changed pixels", changed, "revisions", trace)
        burst.uncheck()
        after = replacement(True)
        assert after.tobytes()==before.tobytes()
        assert changed > 300 and trace == json.loads((work/"revisions.json").read_text())
        # Normalize the already-restored clip to generation 1 for comparison
        # with the separate native session. Use a fixed 80 ms JS main-thread
        # stall after the first pull and deliver a seek before resuming.
        base_revision = int(canvas.get_attribute("data-revision"))-1
        held_trace=[1]
        hold = page.locator("#hold")
        burst.check()

        def seek_tick(tick):
            page.locator("#seek").evaluate("""(el,n) => {
              el.value = n; el.dispatchEvent(new Event("input"));
            }""",tick)
            page.wait_for_function("n=>document.querySelector('canvas').dataset.tick==n",arg=tick)
            return capture()

        third = seek_tick(120)
        assert third.tobytes()!=before.tobytes()
        quarter()

        def attempt(defer,message,action=None):
            hold.set_checked(defer)
            page.evaluate("""() => {
              window.stalled = false;
              const bar = document.querySelector("progress");
              const watcher = new MutationObserver(() => {
                if (!bar.value) return;
                watcher.disconnect();
                const deadline = performance.now()+80;
                while (performance.now()<deadline) {}
                const el = document.querySelector("#seek");
                el.value = 120; el.dispatchEvent(new Event("input"));
                window.stalled = true;
              });
              watcher.observe(bar,{attributes:true});
            }""")
            page.locator("#load").click()
            if defer:
                page.locator("#apply").wait_for()
                assert capture().tobytes()==third.tobytes()
                assert quarter().tobytes()==before.tobytes()
                if action=="edit":
                    page.evaluate("stage([original[0]])")
                page.locator("#cancel" if action=="cancel" else "#apply").click()
            expect(message)
            assert page.evaluate("stalled") and page.locator("#apply").is_hidden()
            assert stats()["budget"]==4
            if defer:
                assert stats()["heldFrames"]>0
            if message != expected:
                assert stats()["upload"]==0
            revision = int(canvas.get_attribute("data-revision"))
            held_trace.append(revision-base_revision)
            if message==expected:
                page.wait_for_function("""n => {
                  const data = document.querySelector("canvas").dataset;
                  return JSON.parse(data.completed).revision==n;
                }""",arg=revision)
                print("Web submit and queue",canvas.get_attribute("data-submitted"),
                      canvas.get_attribute("data-completed"))
            print("Web stalled",message,stats())

        attempt(False,"Unchanged")
        assert capture().tobytes()==third.tobytes()
        attempt(True,"Unchanged")
        assert capture().tobytes()==before.tobytes()
        page.evaluate("stage(variant)")
        page.locator("#load").click()
        page.locator("#apply").wait_for()
        page.get_by_text("Expired",exact=True).wait_for(timeout=16000)
        assert page.locator("#apply").is_hidden() and stats()["upload"]==0
        held_trace.append(int(canvas.get_attribute("data-revision"))-base_revision)
        assert capture().tobytes()==before.tobytes()
        print("Web expired",stats())
        attempt(True,"Cancelled","cancel")
        assert capture().tobytes()==before.tobytes()
        attempt(True,"Source changed","edit")
        assert capture().tobytes()==before.tobytes()
        page.evaluate("stage([variant[0]])")
        attempt(False,expected)
        immediate = quarter()
        assert immediate.tobytes()!=before.tobytes()
        page.evaluate("stage(original)")
        poll(expected)
        held_trace.append(int(canvas.get_attribute("data-revision"))-base_revision)
        assert quarter().tobytes()==before.tobytes()
        page.evaluate("stage(variant)")
        attempt(True,expected)
        after = quarter()
        assert after.tobytes()==immediate.tobytes()
        assert held_trace==json.loads((work/"held.json").read_text()), held_trace
        hold.uncheck()
        burst.uncheck()
        assert page.evaluate("picks") == 1
        page.evaluate("""() => {
          dir.queryPermission = async () => "prompt";
          dir.requestPermission = () => { throw Error("Unexpected permission request"); };
        }""")
        page.locator("#load").click()
        expect("Folder access unavailable. Choose the folder again.")
        assert capture().tobytes() == after.tobytes() and page.evaluate("picks") == 1
        select()
        pin.fill(digest)

    unavailable = browser.new_page()
    unavailable.add_init_script("delete WebAssembly.Suspending")
    unavailable.goto(origin)
    unavailable.get_by_text("This example needs WebAssembly JS Promise Integration.", exact=True).wait_for(timeout=4000)
    assert unavailable.locator("#files").is_disabled()
    unavailable.close()
    data = files[2].read_bytes()
    manifest = files[0].read_bytes()
    mesh = files[1].read_bytes()
    variants = [
        (1, bytes([mesh[0]^1])+mesh[1:], -10, "Content mismatch"),
        (0, manifest + b" ", -14, "Manifest mismatch"),
        (2, data[:-1], -3, "Incomplete file"),
        (2, data + b"x", -9, "File exceeds declared size"),
        (2, bytes([data[0] ^ 1])+data[1:], -10, "Content mismatch"),
    ]
    for i, (index,content,code,message) in enumerate(variants):
        directory = assets / str(i)
        directory.mkdir()
        paths = [directory / f.name for f in files]
        for j,path in enumerate(paths):
            path.write_bytes(content if j==index else files[j].read_bytes())
            stat = files[j].stat()
            os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
            path.chmod(0o444)
        if code == -10:
            assert paths[index].stat().st_mtime_ns == files[index].stat().st_mtime_ns
            assert paths[index].stat().st_size == files[index].stat().st_size
        if code == -14:
            native(directory=directory)  # Valid JSON and payload hashes, different manifest bytes.
        native(error=code,pin=digest,directory=directory)
        select(paths)
        if index==1:
            native(error=code,pin="resume:"+digest,directory=directory)
            page.locator("#reuse").check()
            interrupt()
            expect("Retained 65536 unverified prefix bytes")
        page.locator("#load").click()
        expect(message)
        if index==1:
            assert page.evaluate("starts[0]") == 65536
            page.evaluate("starts.length=0")
            page.locator("#load").click()
            expect(message)
            assert page.evaluate("starts[0]") == 0
            interrupt()
            select()
            assert not page.locator("#cached").text_content()
            page.locator("#reuse").uncheck()
        if code == -14:
            assert page.locator("progress").evaluate("p=>p.value===0")
    select()
    page.locator("#load").click()
    expect(expected)
    assert not errors, errors
    assert set(requests) <= {origin + name for name in ("", "inspect.js", "host.js", "reader.wasm", "preview.js", "list.wgsl", "list.js", "favicon.ico")}, requests
    browser.close()
    http.shutdown()
