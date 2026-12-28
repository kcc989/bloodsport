"""Drive the existing input browser test against a disposable loopback server."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as directory:
    stage = Path(directory)
    shutil.copy(root / "examples/platform-only/index.html", stage)
    shutil.copy(root / "backends/platform-web/host.js", stage)
    subprocess.run(["blood", "build", "platform_web", "--emit", "cdylib",
                    "--target", "wasm32-unknown-unknown", "-o", stage / "button.wasm"],
                   cwd=root, check=True)
    handler = partial(SimpleHTTPRequestHandler, directory=directory)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for test in ("browser.py", "transfer.py"):
                subprocess.run([sys.executable, root / "examples/platform-only/tests" / test],
                               env={**os.environ, "PORT": str(server.server_port)}, check=True)
        finally:
            server.shutdown()
