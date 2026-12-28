"""Recorder disclosure without opening a display, querying focus or reading events."""
import importlib.util
import os
import shutil
import sys

from . import timelines
from .actions import FORMAT
from .observations import FORMAT as OBSERVATIONS


def inventory():
    return dict(format=FORMAT, kind="optional_python_companion", local_probe=False,
                guide="tools/cli/recording/README.md", codec="recording.actions.Map",
                observations=dict(format=OBSERVATIONS, api="recording.observations.Observer",
                                  max_ticks=256, max_fields=16, rgb_bytes=4194304,
                                  timeline=timelines.FORMAT, max_window=timelines.MAX_ROWS,
                                  comparison=dict(mode="exact", frames="opt_in", pins=2)),
                limits=dict(max_events=64, max_bytes=16384, max_ticks=4096, max_hz=240),
                hosts=dict(native="linux-x11-sdl2", browser="linux-x11-chromium",
                           other_windows="unverified", replay="no display required"),
                permissions=dict(recording="inactive", start="explicit_enter", focus="required",
                                 blur="discard", desktop=False, raw_keys=False, text=False,
                                 browser_transport="loopback"),
                pack_flags=["--with-hosts","--with-extras"],
                starter=["tools/cli/bloodsport","new","APP","--kit","KIT","--recorder"],
                check=["python3","controls.py","--status"],
                walkthrough=dict(guide="tools/cli/recording/README.md#compare-a-live-take-with-a-replay",
                                 live=["python3","controls.py","--host","native","--save","take.json",
                                       "--evidence","frames"],
                                 replay=["python3","controls.py","--replay","take.json","--evidence","rebuilt"],
                                 replay_host="offline_native", field="level"))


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
