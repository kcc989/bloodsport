"""Exercise the actual CLI under two injected scheduling policies with no display."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import os
import struct
import subprocess
import zlib


def wire(rows):
    body = struct.pack("<4sIII", b"BSIR", 65536, len(rows), 0)
    for t, kind, key in rows:
        body += struct.pack("<QQIIii",t,0,14,kind,key,0)
    return body + struct.pack("<4sII", b"BSIC", 65536, zlib.crc32(body))


def run(data, mode, expected=None, config="K4"):
    env = {k:v for k,v in os.environ.items() if k not in ("DISPLAY","WAYLAND_DISPLAY")}
    result = subprocess.run(["./pulse-replay",config,mode], input=data, env=env,
                            capture_output=True, timeout=4)
    if expected is None:
        assert result.returncode and not result.stdout, result
    else:
        assert result.returncode == 0 and result.stdout.decode().strip() == expected, result


data = wire([(0,5,0),(1,1,14),(1,1,14),(2,4,0),(4,5,0),(4,1,14),(5,2,14)])
run(data,"exact","Replay 2/2 held=0 batches=5")
run(data,"10ms","Replay 2/2 held=0 batches=2")
run(wire([]),"exact","Replay 0/0 held=0 batches=0")
run(wire([(0,5,0),(2**64-2,1,14)]),"10ms","Replay 1/0 held=1 batches=2")
run(data,"other")
run(data,"exact",config="J4")
run(data[:-1],"exact")
run(wire([(0,1,14),(1,2,13)]),"exact")
run(wire([(i,1,14) for i in range(257)]),"10ms")
print("Standalone headless replay passed exact, grouped, tied, pause and rejection cases")
