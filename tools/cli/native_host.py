"""Run a native game build in a separate process. The host is Blood, see app/native_host.blood."""
import json
from pathlib import Path
import subprocess

from adapters import canonical

# ./bloodsport builds this program before it starts a Python command.
PROGRAM = Path(__file__).resolve().parents[2] / "target/bloodsport-cli"
CHANNELS = ("x", "y", "z", "vx", "vy", "vz", "qx", "qy", "qz", "qw", "mass", "wx", "wy", "wz")


def sample(request, cwd=None, timeout=30):
    return json.loads(subprocess.check_output([PROGRAM, "--host"], cwd=cwd,
                                              input=canonical(request).encode(), timeout=timeout))
