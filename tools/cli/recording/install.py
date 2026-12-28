"""Install the optional focused recorder and selected adapter examples next to a host SDK."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from .verify import FORMAT, verify, inventory
else:
    from verify import FORMAT, verify, inventory

CLI = Path(__file__).resolve().parents[1]
SDK = CLI.parents[1]/"scripts/sdk.py"
CORE = ["recording/" + s for s in ("actions.py", "activation.py", "surfaces.py", "__init__.py",
                                    "verify.py", "capabilities.py", "observations.py", "timelines.py", "README.md")]
TEST = ["players/private_display.py", "recording/window_test.py"]
# Only the run/replay dependency closure is used by the rail adapter.
RAIL = ["bloodsport", "players/transport.py", *[m+".py" for m in (
    "adapters", "diagnose", "diagnostics", "frames", "hosts", "lifecycle", "native_draw",
    "parity", "portable", "portable_build", "projects", "recordings", "scenarios", "seek",
    "sessions", "timeline")],
        *["app/"+p.name for p in sorted((CLI/"app").glob("*.blood"))]]
EXAMPLES = {
    "rail": RAIL + ["rail/"+name for name in ("console.py", "check_panel.py", "panel.c",
                                             "panel.html", "view.blood.in")],
    "afterglow": ["afterglow/"+name for name in ("arrows.json", "live.py", "preview.c",
                                                "record.py", "tape.py", "test_live_tape.py")],
}


def install(archive, dest, examples):
    if dest.exists() or dest.is_symlink():
        raise ValueError("choose a new recorder destination")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        root = Path(folder)/"recorder"
        root.mkdir()
        # Delegate dependency resolution, license selection and auditing to the SDK.
        for mode in ("--install", "--audit"):
            raw = subprocess.check_output([sys.executable, SDK, archive, mode, root/"sdk",
                                           "--package", "platform_native", "--package", "platform_web"])
        host = json.loads(raw)
        paths = set(CORE)
        for example in examples:
            paths.update(TEST, EXAMPLES[example])
        for name in sorted(paths):
            path = CLI/name
            if not path.is_file() or path.resolve() != path:
                raise ValueError(f"missing or linked recorder source: {name}")
            target = root/"tools/cli"/name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        lock = dict(format=FORMAT, examples=sorted(set(examples)), archive_sha256=host["archive_sha256"],
                    files=inventory(root))
        (root/"recorder.json").write_text(json.dumps(lock, sort_keys=True, indent=2)+"\n")
        report = verify(root)
        root.rename(dest)
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--example", action="append", choices=sorted(EXAMPLES), default=[])
    args = parser.parse_args()
    try:
        print(json.dumps(install(args.archive, args.dest.absolute(), args.example)))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.error(str(error))
