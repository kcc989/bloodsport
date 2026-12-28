"""Build an installed starter from its own sources. Requires Python 3.10+ and Blood."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

WASM = "wasm32-unknown-unknown"


def digest(path):
    with path.open("rb") as f:
        sha = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(block)
        return sha.hexdigest()


def verify(folder, config):
    """Check against the installer-generated selection before invoking a compiler."""
    sdk = folder / "sdk"
    sums = sdk / "SHA256SUMS"
    if (sdk.is_symlink() or sums.is_symlink() or not sums.is_file()
            or digest(sums) != config["kit"]["selection_sha256"]):
        raise ValueError("missing or changed SDK checksums, reinstall from the trusted kit")
    expected = {}
    for line in sums.read_text().splitlines():
        sha, name = line.split("  ", 1)
        expected[name] = sha
    for path in sdk.rglob("*"):
        name = path.relative_to(sdk).as_posix()
        if path.is_symlink():
            raise ValueError(f"unexpected SDK link: {name}")
        if path == sums or path.is_dir():
            continue
        if not path.is_file() or expected.pop(name, None) != digest(path):
            raise ValueError(f"unexpected or changed SDK source: {name}")
    if expected:
        raise ValueError(f"missing SDK source: {min(expected)}")
    lock = json.loads((sdk / "sdk.lock.json").read_bytes())
    if any(config["kit"][k] != lock[k] for k in ("revision", "archive_sha256", "requested")):
        raise ValueError("SDK identity differs from project registration")
    return lock


def toolchain(folder):
    text = subprocess.check_output(["blood", "--version"], cwd=folder, text=True).strip()
    if not text.startswith("blood 0.0.25 "):
        raise ValueError(f"expected blood 0.0.25, found {text}")
    return dict(blood=text)


def receipt(out, native, versions, config, binary):
    data = dict(kit=config["kit"], tools=versions, target=platform.machine()+"-linux" if native else WASM,
                application=dict(name=binary.name, sha256=digest(binary)))
    (out / "solver-build.json").write_text(json.dumps(data, indent=2) + "\n")


def build(folder, config, out, native=False, tests=False):
    if native and platform.system() != "Linux":
        raise ValueError("native host libraries currently target Linux")
    kit_solver = config["solver"] and "kit" in config
    if kit_solver:
        verify(folder, config)
        versions = toolchain(folder)
    entry, module = config["entry"], config["module"]
    out.mkdir(parents=True)
    if not native:
        public = folder / "web"
        if public.is_symlink() or any(path.is_symlink() for path in public.rglob("*")):
            raise ValueError("web directory cannot contain symlinks")
        shutil.copytree(public, out, dirs_exist_ok=True)
    work = folder
    markers = bool((config.get("audit") or {}).get("subphases"))
    if native and (config["solver"] or markers):
        # Use the native manifest in a disposable workspace.
        work = out / "stage"
        for path in ("app", "sdk" if kit_solver else "packages"):
            shutil.copytree(folder / path, work / path, ignore=shutil.ignore_patterns("native"))
        shutil.copy(folder / "workspace.blood", work)
        shutil.copy(work / "app/package.native", work / "app/package.blood")
    if native and markers:
        lib = work / "app/native"
        lib.mkdir()
        subprocess.run([os.environ.get("BLOOD_CC", "clang"), "-O2", "-fPIC", "-c", "markers.c",
                        "-o", "native/markers.o"], cwd=work / "app", check=True, stdout=sys.stderr)
        subprocess.run(["ar", "rcsD", "libbs_markers.a", "markers.o"], cwd=lib, check=True, stdout=sys.stderr)
    if tests:
        subprocess.run(["blood", "test"], cwd=work, check=True)
    flags = (["--emit-header", out / (module + ".h"), "-o", out / ("lib" + module + ".so")]
             if native else ["--target", WASM, "-o", out / (module + ".wasm")])
    subprocess.run(["blood", "build", entry, "--emit", "cdylib", *flags],
                   cwd=work, check=True, stdout=sys.stderr)
    if kit_solver:
        receipt(out, native, versions, config, flags[-1])
    if work != folder:
        shutil.rmtree(work)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["native", "web"], required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--test", action="store_true", help="run native Blood tests before linking")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    config = json.loads((folder / "bloodsport.json").read_text())
    if args.output.exists() or args.output.is_symlink():
        parser.error("choose a new output directory")
    if args.test and args.target != "native":
        parser.error("use --target native for tests")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "export"
        build(folder, config, stage, native=args.target == "native", tests=args.test)
        shutil.copytree(stage, args.output)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(f"build: {err}")
