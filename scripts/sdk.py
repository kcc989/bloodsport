"""Build a local Blood source kit from committed files, without host libraries."""
import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
import subprocess
import tarfile

from package_graph import check, index, resolve

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.0.25"
PACKAGES = {"animation": "packages/animation", "assets": "packages/assets",
            "bloodsport.audio": "packages/audio", "gfx": "packages/gfx",
            "input": "packages/input", "platform": "packages/platform",
            "bloodshot": "backends/bloodshot-core", "audio": "vendor/blood/pkg/audio",
            "bs_math": "packages/math"}
PUBLIC = set(PACKAGES) - {"bloodshot", "audio"}
MEMBERS = list(PACKAGES.values())
NOTICES = [f"vendor/{name}/{file}" for name in ("blood", "bloodshot")
           for file in ("LICENSE", "THIRD-PARTY-NOTICES.md")]
NOTICES += ["vendor/bloodshot.lock", "packages/audio/LICENSE", "packages/audio/reuse.json",
            "backends/bloodshot-core/sources.sha256", "vendor/patches/scalar.patch"]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def describe(files, packages=PACKAGES):
    """Ask Blood about the archived manifests, even when the checkout is dirty."""
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for path, data in files.items():
            if path.endswith(".blood"):
                target = stage / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        blood = os.environ.get("BLOOD") or shutil.which("blood") or ROOT / ".tools/blood/blood"
        blood = Path(shutil.which(str(blood)) or blood).resolve()
        output = subprocess.check_output([blood, "--version"], text=True, cwd=stage)
        if not output.startswith(f"blood {VERSION} "):
            raise ValueError(f"expected Blood {VERSION}")
        graph = index(json.loads(subprocess.check_output(
            [blood, "--json", "pkg", "info", name], cwd=stage)) for name in packages)
        check(graph)
        for name, expected in packages.items():
            if graph[name]["path"] != expected or graph[name]["allow_ffi"]:
                raise ValueError(f"unexpected source or FFI requirement for {name}")
        return graph


def hashes(files):
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                   for name, data in sorted(files.items())).encode()


def install(archive, dest, names):
    """Install into a new directory only. Never rewrite the caller's workspace."""
    if dest.exists() or dest.is_symlink():
        raise ValueError(f"destination already exists: {dest}")
    files = {}
    total = 0
    with tarfile.open(archive, "r:gz") as source:
        for entry in source:
            name = entry.name.removeprefix("bloodsport/")
            total += entry.size
            if (not entry.isfile() or entry.name == name or name in files
                    or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_./-]*", name)
                    or any(part in ("", ".", "..") for part in name.split("/"))
                    or total > 32 * 1024 * 1024 or len(files) >= 4096):
                raise ValueError(f"invalid kit member: {entry.name}")
            files[name] = source.extractfile(entry).read()
    if files.pop("SHA256SUMS") != hashes(files):
        raise ValueError("kit checksum mismatch")
    lock = json.loads(files["sdk.lock.json"])
    # Initial format-1 kits predate the standalone math package.
    packages = {key: path for key, path in PACKAGES.items()
                if key != "bs_math" or "packages/math/package.blood" in files}
    if (not isinstance(lock, dict) or lock.get("format") != 1 or lock.get("toolchain") != VERSION
            or files["workspace.blood"] != workspace(list(packages.values()))
            or not isinstance(lock.get("revision"), str)
            or not re.fullmatch("[0-9a-f]{40}", lock["revision"])):
        raise ValueError("incompatible kit format or Blood version")
    graph = describe(files, packages)
    if graph != lock["packages"]:
        raise ValueError("kit graph differs from compiler metadata")
    roots = sorted(set(names or PUBLIC.intersection(graph)))
    if set(roots) - PUBLIC:
        raise ValueError("choose public packages from " + ", ".join(sorted(PUBLIC)))
    chosen = resolve(graph, roots)
    members = [info["path"] for info in chosen.values()]
    selected = {name: files[name] for name in NOTICES + ["SOURCE.txt"]
                if not name.startswith(("packages/", "backends/"))
                or name.startswith(tuple(m + "/" for m in members))}
    for name, data in files.items():
        if name.endswith(".blood") and name.startswith(tuple(m + "/" for m in members)):
            selected[name] = data
    lock.update(packages=chosen, requested=roots, archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
    selected["sdk.lock.json"] = json.dumps(lock, sort_keys=True, indent=2).encode() + b"\n"
    selected["SHA256SUMS"] = hashes(selected)
    dest.mkdir()
    for name, data in selected.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(json.dumps([f"{dest.name}/{member}" for member in members]))


def workspace(members=MEMBERS):
    return ('Workspace { toolchain: "' + VERSION + '", members: ' + json.dumps(members) + ' }\n').encode()


def pack(output):
    revision = git("rev-parse", "HEAD").decode().strip()
    snapshot = git("archive", "--format=tar", revision, *MEMBERS, *NOTICES)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(snapshot)) as source:
        for entry in source:
            if entry.isfile() and (entry.name.endswith(".blood") or entry.name in NOTICES):
                files[entry.name] = source.extractfile(entry).read()
    for required in NOTICES + [m + "/package.blood" for m in MEMBERS]:
        if required not in files:
            raise ValueError(f"missing {required}")
    files["workspace.blood"] = workspace()
    files["SOURCE.txt"] = (
        f"https://github.com/kcc989/bloodsport/tree/{revision}\n"
        "Local evaluation only. No project-wide redistribution license has been selected.\n"
        "Upstream licenses and notices in vendor/ apply to the corresponding sources.\n"
        "Requires Blood 0.0.25. Run blood check from the workspace root.\n").encode()
    lock = dict(format=1, toolchain=VERSION, revision=revision, packages=describe(files))
    files["sdk.lock.json"] = json.dumps(lock, sort_keys=True, indent=2).encode() + b"\n"
    files["SHA256SUMS"] = hashes(files)
    with output.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
        with tarfile.open(mode="w", fileobj=gz) as archive:
            for name, data in sorted(files.items()):
                info = tarfile.TarInfo("bloodsport/" + name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    print(revision, hashlib.sha256(output.read_bytes()).hexdigest(), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="local .tar.gz file")
    parser.add_argument("--install", type=Path, help="install from archive into new directory")
    parser.add_argument("--package", action="append", choices=sorted(PUBLIC))
    args = parser.parse_args()
    if args.package and not args.install:
        parser.error("--package requires --install")
    try:
        if args.install:
            install(args.archive, args.install, args.package)
        else:
            pack(args.archive)
    except (KeyError, OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
