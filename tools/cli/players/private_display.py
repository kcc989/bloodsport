"""Create an authenticated Xvfb display for one local test."""
from contextlib import contextmanager
import os
from pathlib import Path
import select
import struct
import subprocess
import tempfile


@contextmanager
def private_display():
    # FamilyWild matches the display number allocated by -displayfd.
    with tempfile.TemporaryDirectory() as tmp:
        auth = Path(tmp) / "auth"
        cookie = os.urandom(16)
        auth.write_bytes(struct.pack(">HHHH", 65535, 0, 0, 18) + b"MIT-MAGIC-COOKIE-1"
                         + struct.pack(">H", 16) + cookie)
        with subprocess.Popen(["Xvfb", "-displayfd", "1", "-auth", auth, "-nolisten", "tcp",
                               "-screen", "0", "1024x768x24", "-noreset"], stdout=subprocess.PIPE) as host:
            try:
                if not select.select([host.stdout], [], [], 10)[0]:
                    raise RuntimeError("Xvfb startup timeout")
                display = ":" + str(int(host.stdout.readline()))
                os.environ.update(DISPLAY=display, XAUTHORITY=str(auth), SDL_VIDEODRIVER="x11")
                yield display
            finally:
                host.terminate()
                host.wait(timeout=5)
