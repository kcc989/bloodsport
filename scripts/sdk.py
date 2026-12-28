"""Build a local Blood source kit from committed files, without host libraries."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
MEMBERS = ["packages/" + name for name in
           ("animation", "assets", "audio", "gfx", "input", "platform")]
MEMBERS += ["backends/bloodshot-core", "vendor/blood/pkg/audio"]
NOTICES = [f"vendor/{name}/{file}" for name in ("blood", "bloodshot")
           for file in ("LICENSE", "THIRD-PARTY-NOTICES.md")]
NOTICES += ["vendor/bloodshot.lock", "packages/audio/LICENSE", "packages/audio/reuse.json",
            "backends/bloodshot-core/sources.sha256", "vendor/patches/scalar.patch"]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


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
    files["workspace.blood"] = (
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(MEMBERS) + ' }\n').encode()
    files["SOURCE.txt"] = (
        f"https://github.com/kcc989/bloodsport/tree/{revision}\n"
        "Local evaluation only. No project-wide redistribution license has been selected.\n"
        "Upstream licenses and notices in vendor/ apply to the corresponding sources.\n"
        "Requires Blood 0.0.25. Run blood check from this directory.\n").encode()
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n"
        for name, data in sorted(files.items())).encode()
    with output.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
        with tarfile.open(mode="w", fileobj=gz) as archive:
            for name, data in sorted(files.items()):
                info = tarfile.TarInfo("bloodsport/" + name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    print(revision, hashlib.sha256(output.read_bytes()).hexdigest(), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new .tar.gz file")
    pack(parser.parse_args().output)
