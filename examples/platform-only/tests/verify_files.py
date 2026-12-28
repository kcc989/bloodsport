"""Verify the exact C helpers imported from the pinned MIT Bloodshot snapshot."""
import hashlib
from pathlib import Path

root = Path(__file__).resolve().parents[3]
upstream = root / "vendor/bloodshot"
native = root / "backends/platform-native"
data = (upstream / "src/project_posix.h").read_bytes()
if hashlib.sha256(data).hexdigest() != "39a346396e68b51c7a738c4780387d3c21fe9208d833253902194d190e47116d":
    raise SystemExit("Review Bloodshot POSIX helper ranges against vendor/bloodshot.lock")
lines = data.splitlines(keepends=True)
ranges = [(29, 71), (79, 83), (95, 103), (143, 155), (234, 243)]
expected = b"\n".join(b"".join(lines[a-1:b]) for a, b in ranges)
if (native / "project_read.h").read_bytes() != expected:
    raise SystemExit("Native file helper differs from Bloodshot")
if (native / "BLOODSHOT-LICENSE").read_bytes() != (upstream / "LICENSE").read_bytes():
    raise SystemExit("Missing Bloodshot notice")
