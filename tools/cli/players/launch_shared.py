"""Launch observations shared across real SDL and browser windows."""
import hashlib
from pathlib import Path

SCHEMA = "launch.checkpoints.v1"
HERE = Path(__file__).resolve().parent
WEB = HERE.parents[2] / "target/interactive-platform/web"


def validate(action, paused):
    if action not in ("settle", "space", "click", "pause", "resume"):
        raise ValueError("unsupported checkpoint action")
    if paused != (action == "resume"):
        raise ValueError("resume only after pause and before any further action")


def observe(action, status, position):
    return {"action.name": action, "scene.status": status,
            "scene.position": position if status == "Running" else "inactive"}


def provenance(host, files):
    paths = [HERE / "launch_shared.py", HERE / "transport.py", *files]
    return dict(host=host, sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})


def browser_provenance(version):
    files = [HERE / "browser.py", HERE / "launch_page.py"]
    files.extend(WEB / name for name in ("index.html", "scene.wasm", "solver.wasm", "triangle.js",
                                        "host.js", "geometry.wgsl.inc"))
    return provenance("Chromium " + version + " WebGPU, SwiftShader requested", files)
