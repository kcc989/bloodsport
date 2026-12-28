"""Exercise archive compatibility and selective installation via the public command."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from package_graph import check, resolve
from sdk import hashes

stage = Path(sys.argv[1])
graph = json.loads((stage / "graph.json").read_text())
archive = stage / "kit.tar.gz"
sdk = Path(__file__).with_name("sdk.py").resolve()


def install(source, folder, names, error=None):
    args = [sys.executable, sdk, source, "--install", stage / folder]
    for name in names:
        args.extend(["--package", name])
    p = subprocess.run(args, cwd=stage, capture_output=True, text=True)
    if error:
        assert p.returncode != 0 and error in p.stderr, p.stderr
        return
    assert p.returncode == 0, p.stderr
    paths = json.loads(p.stdout)
    expected = resolve(graph, names)
    target = stage / folder
    lock = json.loads((target / "sdk.lock.json").read_text())
    assert lock["packages"] == expected
    assert set(paths) == {folder + "/" + m["path"] for m in expected.values()}
    assert set(target.rglob("package.blood")) == {stage / path / "package.blood" for path in paths}
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=target, check=True)


install(archive, "consumer/sdk", ["input"], "already exists")
install(archive, "rig", ["assets", "animation", "assets"])
install(archive, "math", ["bs_math"])
install(archive, "sound", ["bloodsport.audio"])
install(archive, "bad", ["physics"], "invalid choice")
with tarfile.open(archive) as tar:
    files = {entry.name.removeprefix("bloodsport/"): tar.extractfile(entry).read() for entry in tar}
files.pop("SHA256SUMS")
assert json.loads(files["sdk.lock.json"])["packages"] == resolve(
    graph, ["bs_math", "platform", "input", "gfx", "assets", "animation", "bloodsport.audio"])
for problem, message in [("toolchain", "incompatible"), ("graph", "differs"),
                         ("digest", "checksum"), ("../escape", "invalid kit member")]:
    broken = files.copy()
    lock = json.loads(files["sdk.lock.json"])
    if problem == "toolchain":
        lock["toolchain"] = "0.0.1"
    if problem == "graph":
        lock["packages"]["input"]["deps"].append("bs_world")
    broken["sdk.lock.json"] = json.dumps(lock).encode()
    broken["SHA256SUMS"] = hashes(broken)
    if problem == "digest":
        broken["SOURCE.txt"] += b"?"
    if problem == "../escape":
        broken[problem] = b"?"
    bad = stage / "bad.tar.gz"
    with tarfile.open(bad, "w:gz") as tar:
        for path, data in broken.items():
            item = tarfile.TarInfo("bloodsport/" + path)
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))
    install(bad, "bad", ["platform"], message)
    assert not (stage / "bad").exists()
graph["input"]["deps"].append("bs_world")
try:
    check(graph)
except ValueError as error:
    assert "optional component" in str(error)
else:
    raise AssertionError("unexpected world dependency accepted")
print("Selected dependency closures and kit rejection cases passed")
