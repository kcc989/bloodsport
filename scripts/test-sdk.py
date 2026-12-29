"""Exercise archive compatibility and selective installation via the public command."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

stage = Path(sys.argv[1])
graph = json.loads((stage / "graph.json").read_text())
archive = stage / "kit.tar.gz"
root = Path(__file__).resolve().parents[1]
sdk = [root / "tools/cli/bloodsport", "kit"]
# The host files of an installation with each graphics adapter. tools/cli/app/cli_tests.blood
# checks incomplete adapters.
WEB, GFX = "backends/gfx-web/", "packages/gfx/"
NATIVE = {"backends/gfx-native/" + name for name in (
    "package.blood", "capture.blood", "commands.blood", "list.blood", "lit.blood", "lit_packet.blood", "post.blood",
    "triangle.blood", "build.sh")}
EFFECTS = {*(GFX + name for name in ("particles.wgsl", "decal.wgsl", "extract_particles.py", "effects.sources.json")),
           *("vendor/bloodshot/src/" + name for name in ("sim/particles/system.blood", "sim/particles/particles_tests.blood",
                                                         "core/luma.blood", "mac/shaders/particle.metal.inc"))}
ADAPTERS = {
    "triangle": {WEB + "triangle.js", "vendor/bloodshot/src/linux/geometry.wgsl.inc"},
    "commands": {WEB + "commands.js", WEB + "readback.js"},
    "native": NATIVE,
    "window": {*NATIVE, "backends/gfx-window/package.blood", "backends/gfx-window/screen.blood"},
    "indexed": {WEB + "list.js", WEB + "list.wgsl"},
    "lit": {WEB + "lit.js", WEB + "lit.wgsl"},
    "mesh": {WEB + "mesh.js", WEB + "mesh.wgsl"},
    "post": {WEB + "post.js", WEB + "readback.js"},
    "bloom": {GFX + name + ".wgsl" for name in ("bloom", "bloom_extract", "bloom_reduce", "bloom_expand", "bloom_grade",
                                              "bloom_linear", "shadow")},
    "outline": {GFX + "outline.wgsl", GFX + "shadow.wgsl"},
    "effects": {*EFFECTS, GFX + "shadow.wgsl"},
}


def resolve(graph, names):
    found = {}
    pending = list(names)
    while pending:
        name = pending.pop()
        if name not in found:
            found[name] = graph[name]
            pending.extend(graph[name]["deps"])
    return found


def hashes(files):
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())).encode()


def inventory(path):
    return json.loads(subprocess.check_output([*sdk, path, "--inventory"]))


def install(source, folder, names, error=None):
    args = [*sdk, source, "--install", stage / folder]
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
install(archive, "headless", ["headless"])
install(archive, "math", ["bs_math"])
install(archive, "hierarchy", ["bs_scene"])
install(archive, "bodies", ["bbox3d"])
assert (stage / "bodies/packages/bbox3d/THIRD-PARTY-NOTICES.md").is_file()
assert not (stage / "math/packages/bbox3d").exists()
install(archive, "sound", ["bloodsport.audio"])
install(archive, "bad", ["platform_native"], "package unavailable")
install(archive, "unavailable", ["bs_clock"], "--with-extras")
extras = stage / "extras.tar.gz"
subprocess.run([*sdk, extras, "--with-extras"], check=True)
for name in ("clock", "action", "world", "replay"):
    install(extras, name, ["bs_" + name])
    assert (stage / name / "extras/replay/LICENSE.bloodshot").exists() == (name == "replay")
    assert not (stage / name / "packages").exists()
install(extras, "inspector", ["bs_inspector"])
assert not (stage / "inspector/extras").exists()
assert (stage / "inspector/tools/inspector/observe.blood").is_file()
subprocess.run([*sdk, extras, "--install", stage / "ordinary"], check=True)
assert not (stage / "ordinary/extras").exists()
combined = stage / "combined.tar.gz"
subprocess.run([*sdk, combined, "--with-hosts", "--with-extras"], check=True)
# Every committed capability manifest, including nested optional adapters,
# must be independently selectable from a combined kit.
portable = inventory(archive)
assert portable["hosts"] == [] and portable["gfx_adapters"] == []
assert {"headless", "physics", "character"} <= set(portable["selectable"])
report = inventory(combined)
packages = report["packages"]
assert set(report["selectable"]) == packages.keys() - {"audio", "bloodshot", "bnav"}
assert set(report["gfx_adapters"]) == {*ADAPTERS, "shaders"}
assert {"platform_native", "audio_sdl"} <= set(report["hosts"])
tracked = subprocess.check_output(["git", "ls-files", "packages", "backends", "extras", "tools/inspector"],
                                  cwd=root, text=True).splitlines()
# gfx-native and gfx-window are adapters of gfx: they need bgpu, so they are not packages of this workspace.
assert {path for path in tracked if path.endswith("/package.blood")} - ADAPTERS["window"] == {
    item["path"] + "/package.blood" for item in packages.values() if not item["path"].startswith("vendor/")}
install(combined, "sensors", ["sensing"])
install(combined, "body", ["physics"])
assert not (stage / "body/extras").exists()
install(extras, "scanner", ["sensing"])
install(archive, "no-extras", ["sensing"], "--with-extras")
install(combined, "timed", ["bs_clock", "gfx"])
assert not (stage / "timed/extras/world").exists()
extended = stage / "hosts.tar.gz"
repeat = stage / "repeat-hosts.tar.gz"
for path in (extended, repeat):
    subprocess.run([*sdk, path, "--with-hosts"], check=True)
assert extended.read_bytes() == repeat.read_bytes()
install(extended, "no-actions", ["sensing"], "--with-extras")
install(extended, "implicit", [], "require explicit")
install(extended, "images", ["assets"])
assert (stage / "images/packages/assets/cook_texture.py").is_file()
assert not (stage / "rig/packages/assets/cook_texture.py").exists()
assert not (stage / "images/backends/gfx-web").exists()
install(extended, "only-input", ["input"])
assert not (stage / "only-input/backends").exists()
install(archive, "navigation", ["bloodsport.nav"])
nav = stage / "navigation"
assert (nav / "packages/bnav/THIRD-PARTY-NOTICES.md").is_file()
assert not (nav / "backends").exists()
assert not (stage / "math/packages/bnav").exists()
install(archive, "no-web", ["nav_web"], "--with-hosts")
install(extended, "browser-nav", ["nav_web"])
assert (stage / "browser-nav/backends/nav-web/exports.blood").is_file()
assert (stage / "browser-nav/packages/bnav/LICENSE").is_file()
assert json.loads((stage / "browser-nav/sdk.lock.json").read_text())["hosts"] == {}
install(extended, "browser-events", ["platform_web"])
assert (stage / "browser-events/backends/platform-web/host.js").is_file()
assert not (stage / "browser-events/backends/nav-web").exists()
install(extended, "web-sound", ["bloodsport.audio"])
web_audio = stage / "web-sound/backends/audio-web"
assert (web_audio / "output.mjs").is_file()
assert (web_audio / "queue-processor.mjs").is_file()
assert not (stage / "sound/backends/audio-web").exists()
assert not (stage / "web-sound/backends/gfx-web").exists()
install(extended, "pose", ["physical_pose"])
assert not (stage / "pose/packages/physics/character").exists()
for name in ("platform_native", "audio_sdl"):
    install(extended, name, [name])
    lock = json.loads((stage / name / "sdk.lock.json").read_text())
    assert set(lock["hosts"]) == {name}
    assert set(lock["hosts"][name]) == {path for path in tracked
        if path.startswith(graph[name]["path"] + "/") and path.endswith((".c", ".h", "reuse.json", "LICENSE"))}
install(extended, "controller", ["character"])
assert (stage / "controller/packages/physics/character/lib.blood").is_file()
assert set(json.loads((stage / "controller/sdk.lock.json").read_text())["hosts"]) == set()
# Adapter requests are repeatable, order-independent and audited as part
# of the selection. Keep the plain --package gfx path backward compatible.
expected = {path for path in tracked if path.startswith(GFX) and path.endswith(".wgsl")} | ADAPTERS["effects"]
for name, paths in {**ADAPTERS, "shaders": expected}.items():
    target = stage / ("gfx-" + name)
    flags = ["--package", "gfx", "--gfx-adapter", name]
    subprocess.run([*sdk, extended, "--install", target, *flags],
                   check=True, stdout=subprocess.DEVNULL)
    lock = json.loads((target / "sdk.lock.json").read_text())
    assert lock["gfx_adapters"] == [name]
    assert set(lock["hosts"]["gfx"]) == set(paths)
    assert all((target / path).is_file() for path in paths)
    assert set(lock["packages"]) == {"gfx"}
mixed = stage / "gfx-combined"
flags = ["--package", "gfx", "--gfx-adapter", "commands", "--gfx-adapter", "post"]
subprocess.run([*sdk, extended, "--install", mixed, *flags],
               check=True, stdout=subprocess.DEVNULL)
checked = subprocess.check_output([*sdk, extended, "--audit", mixed,
                                   *flags[:2], *flags[-2:], *flags[2:]])
assert json.loads(checked)["gfx_adapters"] == ["commands", "post"]
for source, options in [(extended, ["--audit", mixed, *flags[:-2]]),
                        (extended, ["--install", stage / "wrong-root", "--package", "assets",
                                    "--gfx-adapter", "mesh"]),
                        (archive, ["--install", stage / "portable-host", *flags]),
                        (stage / "invalid-pack.tar.gz", ["--gfx-adapter", "mesh"])]:
    failure = subprocess.run([*sdk, source, *options], capture_output=True, text=True)
    assert failure.returncode and "bloodsport: " in failure.stderr, failure
install(extended, "scene", ["physics", "animation", "gfx"])
scene = stage / "scene"
assert not (scene / "packages/physics/rig").exists()
assert not (scene / "packages/physics/character").exists()
assert (scene / "packages/bbox3d/LICENSE").is_file()
assert (scene / "backends/gfx-web/triangle.js").is_file()
assert not (scene / "packages/audio").exists()
assert not (scene / "packages/nav").exists()
assert (scene / "backends/gfx-web/list.js").is_file()
assert (scene / "backends/gfx-web/commands.js").is_file()
assert (scene / "backends/gfx-web/readback.js").is_file()
for path in ("backends/gfx-web/lit.js", "backends/gfx-web/post.js", "backends/gfx-web/mesh.wgsl", "packages/gfx/shadow.wgsl"):
    assert (scene / path).is_file()
for path in [*EFFECTS, *ADAPTERS["bloom"]]:
    assert (scene / path).is_file()
    assert not (stage / "web-sound" / path).exists()
    assert not (stage / "ordinary" / path).exists()
assert subprocess.check_output([sys.executable, scene / "packages/gfx/extract_particles.py"]) == (
    scene / "packages/gfx/particles.blood").read_bytes()
assert (scene / "backends/gfx-web/lit.js").is_file()
assert (scene / "backends/gfx-web/lit.wgsl").is_file()
audit = [*sdk, extended, "--audit", scene, "--package", "animation",
         "--package", "physics", "--package", "gfx"]
assert json.loads(subprocess.check_output(audit)) == json.loads((scene / "sdk.lock.json").read_text())
for name in ("packages/gfx/shadow.blood", "backends/gfx-web/list.wgsl", "sdk.lock.json"):
    path = scene / name
    original = path.read_bytes() if path.exists() else None
    path.write_bytes(b"changed")
    failure = subprocess.run(audit, capture_output=True, text=True)
    assert failure.returncode and name in failure.stderr, failure.stderr
    if original is None:
        path.unlink()
    else:
        path.write_bytes(original)
with tarfile.open(extended) as tar:
    changed = {e.name.removeprefix("bloodsport/"): tar.extractfile(e).read() for e in tar}
changed.pop("SHA256SUMS")
# Adding a new shader to a complete archive and recomputing only the outer
# checksum must fail against the original source lock.
for folder, root, name, extra in [
        ("unlocked", "gfx", GFX + "test_pass.wgsl", b"// unexpected shader"),
        ("drift", "audio_sdl", "backends/audio-sdl/queue.c", b"// drift")]:
    modified = {**changed, name: changed.get(name, b"") + extra}
    modified["SHA256SUMS"] = hashes(modified)
    with tarfile.open(repeat, "w:gz") as tar:
        for path, data in modified.items():
            item = tarfile.TarInfo("bloodsport/" + path)
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))
    install(repeat, folder, [root], "host source lock mismatch")
with tarfile.open(archive) as tar:
    files = {entry.name.removeprefix("bloodsport/"): tar.extractfile(entry).read() for entry in tar}
files.pop("SHA256SUMS")
assert json.loads(files["sdk.lock.json"])["packages"] == resolve(
    graph, ["headless", "bs_scene", "bs_math", "platform", "input", "gfx", "assets", "animation", "bloodsport.audio",
            "bbox3d", "bloodsport.nav", "physics", "character", "physical_pose"])
assert files["LICENSE"] == (Path(__file__).resolve().parents[1] / "LICENSE").read_bytes() == (stage / "math/LICENSE").read_bytes()
# The first kits had no license of the SDK itself.
older = {path: data for path, data in files.items() if path != "LICENSE"}
older["SHA256SUMS"] = hashes(older)
with tarfile.open(stage / "older.tar.gz", "w:gz") as tar:
    for path, data in older.items():
        item = tarfile.TarInfo("bloodsport/" + path)
        item.size = len(data)
        tar.addfile(item, io.BytesIO(data))
install(stage / "older.tar.gz", "older", ["bs_math"])
assert not (stage / "older/LICENSE").exists()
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
    rejected = subprocess.run([*sdk, bad, "--inventory"], capture_output=True, text=True)
    assert rejected.returncode and message in rejected.stderr and not rejected.stdout
    assert not (stage / "bad").exists()
print("Selected dependency closures and kit rejection cases passed")
