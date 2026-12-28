"""Build and serve browser projects for the commands that control a page. app/browser.blood has the others."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from portable_build import build  # noqa: F401

HOSTS = ("graphics", "physics")
PROTOCOL = "webgpu.v1"


def server(folder, port, content=None):
    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/content.json" and content:
                try:
                    if content.is_symlink() or not content.is_file():
                        raise ValueError()
                    with content.open("rb") as file:
                        data = file.read(65537)
                    if len(data) > 65536:
                        raise ValueError()
                except (ValueError, OSError):
                    self.send_error(400)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            else:
                super().do_GET()


    if not 0 <= port <= 65535:
        raise ValueError("invalid port")
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(folder)))
