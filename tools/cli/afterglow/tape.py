"""Run a bounded Afterglow action tape on an installed build, or verify it afresh."""
import argparse
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Thread

import numpy as np
from PIL import Image
from playwright.sync_api import Error as BrowserError, sync_playwright

from record import NATIVE_HOST, observe, sha, write

HOST = "a4bab7b714a620708e86efe41153e49358bb8bdb3b17a7f7eef4ec6c16455d85"
FORMAT = "afterglow.tape.1"
RECEIPT = "afterglow.replay.1"
WEB = ("app.wasm", "solver.wasm", "index.html", "studio.js", "commands.js", "readback.js",
       "knight.rgba", "knight.glb", "scene.wgsl", "display.wgsl", "shadow.wgsl", "outline.wgsl")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate JSON field")
    return result


def read(path, limit):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit, "bad file or size")
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def expand(tape):
    require(type(tape) is dict and tape.keys() == {"format", "events", "frames"}
            and tape["format"] == FORMAT, "expected " + FORMAT)
    frames = tape["frames"]
    require(type(frames) is list and 1 <= len(frames) <= 8
            and all(type(i) is int and 0 <= i < 120 for i in frames)
            and sorted(set(frames)) == frames, "choose 1..8 increasing capture ticks in 0..119")
    events = tape["events"]
    require(type(events) is list and len(events) <= 32, "expected up to 32 input transitions")
    held, previous = False, -1
    keys = bytearray(120)
    for event in events:
        require(type(event) is dict and event.keys() == {"tick", "space"}
                and type(event["tick"]) is int and previous < event["tick"] < 120
                and type(event["space"]) is bool and event["space"] != held,
                "expected increasing Space transitions in ticks 0..119")
        previous, held = event["tick"], event["space"]
        keys[previous:] = bytes([held]) * (120-previous)
    return keys


def stage(app, tmp, gpu):
    web = tmp / "web"
    web.mkdir()
    for name in WEB:
        shutil.copyfile(app / "web" / name, web / name)
    files = ("capture.c", "libtrace.so", "trace.h", "sdk/sdk.lock.json",
             "sdk/backends/gfx-wgpu/capture.h", "sdk/backends/gfx-wgpu/commands.h",
             "sdk/vendor/bloodshot/src/linux/compute_instance.h")
    for name in files:
        (tmp / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(app / name, tmp / name)
    require(sha(tmp / "capture.c") == NATIVE_HOST and sha(web / "studio.js") == HOST,
            "unsupported Afterglow host revision")
    return dict(native={name: sha(tmp / name) for name in files},
                web={name: sha(web / name) for name in WEB},
                wgpu=sha(gpu / "lib/libwgpu_native.so"), adapter=sha(Path(__file__)),
                observations=sha(Path(__file__).with_name("record.py")))


def native(tmp, gpu, keys, frames):
    # Adapt only a disposable copy of the pinned fixture's input and shot list.
    c = (tmp / "capture.c").read_text()
    c = c.replace("keys[12]=1;", 'CHECK(load("keys.bin",keys,120)==120);')
    c = c.replace("event>13 && event<120", "event>=1 && event<=120")
    begin = c.index("={{3,2,100}")
    end = c.index(";", begin)
    c = c[:begin] + "={" + ",".join("{%d,2,100}" % tick for tick in frames) + "}" + c[end:]
    c = c.replace("i<6;i++", "i<sizeof shots/sizeof shots[0];i++")
    (tmp / "capture.c").write_text(c)
    (tmp / "keys.bin").write_bytes(keys)
    subprocess.run(["clang", "-O2", "-std=c23", "-I", "sdk/backends/gfx-wgpu",
        "-I", "sdk/vendor/bloodshot/src/linux", "--embed-dir=web", "-I", gpu / "include",
        "capture.c", "-L", ".", "-ltrace", "-L", gpu / "lib", "-lwgpu_native", "-o", "capture"],
        cwd=tmp, check=True, timeout=60)
    libs = os.pathsep.join((str(tmp), str(gpu / "lib"), os.getenv("LD_LIBRARY_PATH", "")))
    log = subprocess.check_output(["./capture"], cwd=tmp, text=True, timeout=120,
                                  env=dict(os.environ, LD_LIBRARY_PATH=libs))
    fields = dict(line.split(" ", 1) for line in log.splitlines() if " " in line)
    return int(fields["landing"]), dict(adapter=fields["Adapter"], type=fields["Type"],
                                       capture_sha256=sha(tmp / "capture"))


def browser(tmp, keys, frames, landing, out):
    js = tmp / "web/studio.js"
    code = js.read_text().replace('if(+$("jump").value<120) tape[+$("jump").value]=1;',
                                  "tape.set(window.heldKeys);")
    # Read the public output buffers as bytes to preserve signed zero.
    code = code.replace("window.studio={", """window.studio={
      renderer:adapter.info.architecture,
      raw:()=>[bytes(rows,5760),bytes(pcm,38400)].map(a=>btoa(String.fromCharCode(...a))),""")
    js.write_text(code)
    handler = partial(SimpleHTTPRequestHandler, directory=js.parent)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            client = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                      "--use-angle=vulkan", "--enable-unsafe-swiftshader"])
            page = client.new_page()
            page.add_init_script("window.heldKeys=" + json.dumps(list(keys)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.wait_for_function("!!window.studio")
            require(page.evaluate("studio.report().landing") == landing, "landing mismatch")
            for filename, raw in zip(("motion.bin", "impact.f32"), page.evaluate("studio.raw()"), strict=True):
                require(base64.b64decode(raw, validate=True) == (tmp / filename).read_bytes(),
                        f"cross-host byte mismatch in {filename}")
                shutil.copyfile(tmp / filename, out / filename)
            peaks = []
            for i, tick in enumerate(frames):
                uri = page.evaluate("""async t => {
                  await studio.wait(); studio.draw(t);
                  return document.querySelector("canvas").toDataURL();
                }""", tick)
                web = Image.open(BytesIO(base64.b64decode(uri.split(",")[1]))).convert("RGB")
                local = Image.frombytes("RGBA", (768, 512), (tmp / f"frame-{i}.rgba").read_bytes()).convert("RGB")
                require(web.size == local.size and np.std(np.asarray(local)) > 20, "unexpected render")
                peak = int(np.abs(np.asarray(web, int)-np.asarray(local, int)).max())
                require(peak <= 1, f"cross-host RGB mismatch at tick {tick}")
                peaks.append(peak)
                local.save(out / f"native-{tick}.png")
                web.save(out / f"browser-{tick}.png")
            info = dict(version=client.version, renderer=page.evaluate("studio.renderer"))
            page.evaluate("studio.close()")
            client.close()
            return info, peaks
        finally:
            server.shutdown()


def run(app, dest, source, replay):
    require(not dest.exists() and not dest.is_symlink(), "choose a new result directory")
    tape = read(source / "tape.json" if replay else source, 8192)
    keys = expand(tape)
    frames = tape["frames"]
    gpu = Path(os.environ["WGPU_HOME"]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        out = tmp / "result"
        out.mkdir()
        build = stage(app, tmp, gpu)
        names = ["tape.json", "inputs.json", "motion.bin", "impact.f32", "record.json"]
        names.extend(f"{host}-{tick}.png" for tick in frames for host in ("browser", "native"))
        if replay:
            saved = read(source / "receipt.json", 16384)
            require(type(saved) is dict and saved.get("format") == RECEIPT
                    and saved.get("build") == build, "stale replay build or schema")
            require(type(saved.get("files_sha256")) is dict and saved["files_sha256"].keys() == set(names),
                    "unexpected evidence file list")
            for name in names:
                path = source / name
                require(path.is_file() and not path.is_symlink() and path.stat().st_size < 2097152
                        and sha(path) == saved["files_sha256"][name], f"damaged evidence {name}")
        landing, local = native(tmp, gpu, keys, frames)
        samples = np.fromfile(tmp / "impact.f32", "<f4")
        motion = np.fromfile(tmp / "motion.bin", "<f4")
        require(samples.size == 9600 and motion.size == 1440 and np.isfinite(samples).all()
                and np.isfinite(motion).all() and bool(samples.any()) == bool(landing),
                "unexpected motion or impact block")
        web, peaks = browser(tmp, keys, frames, landing, out)
        write(out / "tape.json", tape)
        observe(out, [dict(space=bool(v)) for v in keys], landing, "afterglow.motion.1")
        receipt = dict(format=RECEIPT, build=build, native=local, browser=web, landing=landing,
                       rgb8_max=peaks, files_sha256={name: sha(out / name) for name in names})
        if replay:
            require(json.dumps(saved, sort_keys=True) == json.dumps(receipt, sort_keys=True),
                    "fresh replay differs from receipt")
        write(out / "receipt.json", receipt)
        shutil.copytree(out, dest)
    return dict(verified_replay=replay, landing=landing, frames=frames, rgb8_max=peaks,
                native=local, browser=web, inputs_sha256=receipt["files_sha256"]["inputs.json"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--tape", type=Path)
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.studio.resolve(), args.output.absolute(),
                             args.tape or args.replay, args.replay is not None)))
    except (KeyError, ValueError, OSError, BrowserError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + "\n")
