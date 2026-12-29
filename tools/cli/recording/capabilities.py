"""Recorder disclosure without opening a display, querying focus or reading events."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys


def inventory():
    return json.loads(Path(__file__).with_name("capabilities.json").read_bytes())


def status():
    info = inventory()
    # Hints only. A DISPLAY variable cannot establish focus or authorization.
    def check(**checks):
        return dict(missing=[name for name,ok in checks.items() if not ok],
                    readiness="unverified" if all(checks.values()) else "missing_prerequisites")

    base = dict(blood=bool(shutil.which("blood")))
    window = dict(**base, linux=sys.platform.startswith("linux"), x11=bool(os.getenv("DISPLAY")))
    info.update(local_probe=True, focus="unchecked", prerequisites=dict(
        replay=check(**base), native=check(**window, clang=bool(shutil.which("clang"))),
        browser=check(**window, playwright=importlib.util.find_spec("playwright") is not None,
                      chromium=bool(shutil.which(os.getenv("CHROMIUM", "/usr/bin/chromium"))))))
    return info
