#!/usr/bin/env python3
"""Build, run, inspect and capture Bloodsport applications. Requires Python 3.10+ and Blood 0.0.25."""
# Start this through ./bloodsport, which runs the commands that moved to Blood (see app/) itself.
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import diagnostics
import projects


def main():
    parser = argparse.ArgumentParser(prog="bloodsport", description=__doc__)
    parser.add_argument("--diagnostics", type=Path, metavar="NEW.json", help="save command outcome and recovery argv")
    subs = parser.add_subparsers(dest="command", required=True)
    args = parser.parse_args()
    with diagnostics.report(args):
        return dispatch(args)


def dispatch(args):
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        cwd = getattr(args, "project", None)
        if getattr(args, "isolated", False):
            if not cwd:
                raise ValueError("isolated execution requires --project")
            args.project = cwd = projects.isolate(cwd, directory)
        if not cwd:
            raise ValueError("start this command through tools/cli/bloodsport")
        projects.prepare(args, directory)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, ImportError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(f"bloodsport: {err}")
