"""Two local hosts for an external Blood graphics project, no network listener."""
from base64 import b64decode
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import failure_pixels
import native_host
from players.transport import emit

SIZE = (640, 400)
ORIGIN = "http://127.0.0.1"


def command(action):
    if action == "near":
        return dict(steps=1, move=[140, 200])
    if action == "clear":
        return dict(steps=1, move=[320, 200])
    if action in ("left", "right"):
        return dict(steps=1, move=[180 if action == "left" else 460, 200])
    scale = {"compact": .5, "medium": .75, "full": 1}[action]
    return dict(steps=1, content=dict(schema="triangle.content.1", snapshot="pointer.1", fields=dict(scale=scale)))


def values(row):
    return {"shape.radius": round(row["radius"]), "shape.scale": row["scale"], "cursor.x": round(row["x"])}


def publish(request, step, provenance):
    if not request.get("selection"):
        return emit("pointer.lab.1", request, step, provenance)
    if request["sweep"]:
        sources = [Path(__file__), Path(native_host.__file__), native_host.PROGRAM, Path(__file__).resolve().parents[1]/"players/transport.py"]
        if provenance["host"] != "native":
            sources.extend(Path("web-build")/name for name in ("controls.js", "index.html", "triangle.js"))
        provenance["source"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    # The application owns the selection lifetime independently of the triangle.
    selection = None
    serial = frame = 0

    def select(action):
        nonlocal selection, serial, frame
        if action == "clear":
            selection = None
        elif action in ("left", "right", "near") and selection is None:
            serial += 1
            selection = {"id": serial}
        elif selection is None:
            raise ValueError("select a shape before tuning")
        fields, capture = step(action)
        frame += 1
        fields.update({"selection.id": selection["id"] if selection else 0, "host.frame": frame})
        if request["sweep"]:
            gap = min(fields["cursor.x"], SIZE[0] - fields["cursor.x"]) - fields["shape.radius"]
            fields["layout.error"] = abs(gap - 50)
        return fields, capture

    emit("pointer.layout.1" if request["sweep"] else "pointer.selection.1", request, select, provenance)


def native(request):
    from PIL import Image
    library = Path("native-build/libdraw.so").resolve(strict=True)
    failure_pixels.program(build=False)
    history, state = [], None
    provenance = dict(host="native", binary=hashlib.sha256(library.read_bytes()).hexdigest())

    def step(action):
        nonlocal state
        history.append(command(action))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "geometry.bin"
            sample = native_host.sample(dict(abi="pointer.v1", library=str(library), commands=history,
                surfaces=[SIZE]*len(history), save_pointer=True, saved=state, restore_at=len(history)-1,
                capture=str(path)))
            state = sample["checkpoints"][-1]
            data = path.read_bytes()
        def capture(dest):
            with tempfile.TemporaryDirectory() as tmp:
                raw, info = failure_pixels.render(Path(tmp), Path.cwd() / "app", data, SIZE, build=False)
                if request["pin_renderer"]:
                    renderer = dict(api="bgpu", adapter=info["renderer"], kind=info["adapter_type"],
                                    runtime=info["files"]["readback"])
                    if provenance.setdefault("renderer", renderer) != renderer:
                        raise ValueError("native renderer changed during recording")
                    provenance["source"]["shader"] = info["files"]["geometry.wgsl.inc"]
                if dest is not None:
                    Image.frombytes("RGBA", SIZE, raw).save(dest)
        if request["pin_renderer"] and len(history) == 1 and not os.getenv("BLOODSPORT_PLAY_FRAMES"):
            capture(None)
        return values(sample["rows"][0]), capture

    publish(request, step, provenance)


def answer(route, site):
    """Serve files of the web build only, without an HTTP listener."""
    url = urlsplit(route.request.url)
    path = (site / (unquote(url.path).lstrip("/") or "index.html")).resolve()
    local = (url.scheme, url.netloc, route.request.method) == ("http", "127.0.0.1", "GET")
    if local and path.is_relative_to(site) and path.is_file():
        route.fulfill(path=path)
    else:
        route.abort()


def web(request):
    from playwright.sync_api import sync_playwright
    site = Path("web-build").resolve(strict=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        ctx = browser.new_context(viewport=dict(width=SIZE[0], height=SIZE[1]), service_workers="block")
        ctx.route("**/*", lambda route: answer(route, site))
        page = ctx.new_page()
        page.goto(ORIGIN + "/?controlled=1")
        page.wait_for_function("() => !!window.bloodsport", timeout=8000)
        def step(action):
            cmd = command(action)
            if "move" in cmd:
                page.mouse.move(*cmd["move"])
            row, png = page.evaluate("""cmd => [window.bloodsport.step(cmd),
                document.querySelector('canvas').toDataURL().split(',')[1]]""", cmd)
            return values(row), lambda path: path.write_bytes(b64decode(png, validate=True))
        provenance = dict(host="Chromium " + browser.version,
                          binary=hashlib.sha256((site / "draw.wasm").read_bytes()).hexdigest())
        if request["pin_renderer"]:
            provenance["renderer"] = dict(api="Chromium WebGPU", runtime=browser.version,
                                          adapter=page.evaluate("window.bloodsport.renderer"))
        publish(request, step, provenance)
        browser.close()


def main(host, selection=False, sweep=False, pin_renderer=False):
    request = dict(commands=(line.strip() for line in sys.stdin)) if sys.argv[1:] == ["--interactive"] else json.load(sys.stdin)
    if request.get("start") or request.get("snapshot"):
        raise ValueError("replay from tick zero")
    request.update(selection=selection, sweep=sweep, pin_renderer=pin_renderer)
    (native if host == "native" else web)(request)
