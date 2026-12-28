"""Exercise archive compatibility and selective installation via the public command."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from package_graph import check, resolve
from sdk import (BLOOM, LINEAR, GFX_ADAPTERS, NAV_RECIPES, EFFECT_INPUTS, EFFECT_RECORD,
                 EFFECTS, adapters_for, hashes, hosts, public_shaders, shader_sources, sources)

stage = Path(sys.argv[1])
graph = json.loads((stage / "graph.json").read_text())
archive = stage / "kit.tar.gz"
sdk = Path(__file__).with_name("sdk.py").resolve()


def inventory(path):
    return json.loads(subprocess.check_output([sys.executable, sdk, path, "--inventory"]))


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
install(archive, "headless", ["headless"])
install(archive, "math", ["bs_math"])
install(archive, "hierarchy", ["bs_scene"])
install(archive, "bodies", ["bbox3d"])
assert (stage / "bodies/packages/bbox3d/THIRD-PARTY-NOTICES.md").is_file()
assert not (stage / "math/packages/bbox3d").exists()
install(archive, "sound", ["bloodsport.audio"])
install(archive, "bad", ["physics"], "package unavailable")
install(archive, "unavailable", ["bs_clock"], "--with-extras")
extras = stage / "extras.tar.gz"
subprocess.run([sys.executable, sdk, extras, "--with-extras"], check=True)
for name in ("clock", "action", "world", "replay"):
    install(extras, name, ["bs_" + name])
    assert (stage / name / "extras/replay/LICENSE.bloodshot").exists() == (name == "replay")
    assert not (stage / name / "packages").exists()
install(extras, "inspector", ["bs_inspector"])
assert not (stage / "inspector/extras").exists()
assert (stage / "inspector/tools/inspector/observe.blood").is_file()
subprocess.run([sys.executable, sdk, extras, "--install", stage / "ordinary"], check=True)
assert not (stage / "ordinary/extras").exists()
combined = stage / "combined.tar.gz"
subprocess.run([sys.executable, sdk, combined, "--with-hosts", "--with-extras"], check=True)
# Every committed capability manifest, including nested optional adapters,
# must be independently selectable from a combined kit.
portable = inventory(archive)
assert portable["hosts"] == [] and portable["gfx_adapters"] == []
assert "headless" in portable["selectable"] and "physics" not in portable["selectable"]
report = inventory(combined)
packages = report["packages"]
assert set(report["selectable"]) == packages.keys() - {"audio", "bloodshot"}
assert set(report["gfx_adapters"]) == {*GFX_ADAPTERS, "shaders"}
assert {"platform_native", "audio_sdl", "physics"} <= set(report["hosts"])
tracked = subprocess.check_output(["git", "ls-files", "packages", "backends", "extras", "tools/inspector"],
                                  cwd=sdk.parents[1], text=True).splitlines()
# gfx-native is an adapter of gfx: it needs bgpu, so it is not a package of this workspace.
assert {path for path in tracked if path.endswith("/package.blood")} - set(GFX_ADAPTERS["native"]) == {
    item["path"] + "/package.blood" for item in packages.values() if not item["path"].startswith("vendor/")}
graph["sensing"] = dict(path="packages/physics/sensing", version="0.1.0",
                        deps=["bs_action", "physics"], caps=[], allow_ffi=False)
check(graph)
try:
    check({**graph, "input": {**graph["input"], "deps": ["sensing"]}})
except ValueError as error:
    assert "optional component" in str(error)
else:
    raise AssertionError("transitive optional dependency allowed")
install(combined, "sensors", ["sensing"])
install(combined, "body", ["physics"])
assert not (stage / "body/extras").exists()
install(extras, "no-solver", ["sensing"], "--with-hosts")
install(combined, "timed", ["bs_clock", "gfx"])
assert not (stage / "timed/extras/world").exists()
extended = stage / "hosts.tar.gz"
repeat = stage / "repeat-hosts.tar.gz"
for path in (extended, repeat):
    subprocess.run([sys.executable, sdk, path, "--with-hosts"], check=True)
assert extended.read_bytes() == repeat.read_bytes()
install(extended, "no-actions", ["sensing"], "--with-extras")
install(extended, "implicit", [], "require explicit")
install(extended, "images", ["assets"])
assert (stage / "images/packages/assets/cook_texture.py").is_file()
assert not (stage / "rig/packages/assets/cook_texture.py").exists()
assert not (stage / "images/backends/gfx-web").exists()
install(extended, "only-input", ["input"])
assert not (stage / "only-input/backends").exists()
install(archive, "no-nav", ["bloodsport.nav"], "package unavailable")
install(archive, "no-web", ["nav_web"], "--with-hosts")
install(extended, "browser-nav", ["nav_web"])
webnav = stage / "browser-nav/backends/nav-web"
assert (webnav / "host.mjs").is_file()
assert (webnav / "package-lock.json").is_file()
for path in NAV_RECIPES:
    assert (stage / "browser-nav" / path).is_file()
    assert not (stage / "ordinary" / path).exists()
assert not (webnav / "recipe-generator.mjs").exists()
assert not (webnav / "steering.mjs").exists()
assert not (stage / "browser-nav/packages").exists()
install(extended, "browser-events", ["platform_web"])
assert (stage / "browser-events/backends/platform-web/host.js").is_file()
assert not (stage / "browser-events/backends/nav-web").exists()
install(extended, "web-sound", ["bloodsport.audio"])
web_audio = stage / "web-sound/backends/audio-web"
assert (web_audio / "output.mjs").is_file()
assert (web_audio / "queue-processor.mjs").is_file()
assert not (stage / "sound/backends/audio-web").exists()
assert not (stage / "web-sound/backends/gfx-web").exists()
install(extended, "detour", ["bloodsport.nav"])
nav = stage / "detour"
assert (nav / "packages/nav/detour.cpp").is_file()
assert (nav / "backends/nav-web/steering.mjs").is_file()
assert not (nav / "backends/physics-rapier").exists()
assert not any((nav / path).exists() for path in NAV_RECIPES)
assert set(json.loads((nav / "sdk.lock.json").read_text())["hosts"]) == {"bloodsport.nav"}
nested = {"root/package.blood": b"", "root/core/x.blood": b"", "root/other/package.blood": b"",
          "root/other/deep/x.blood": b""}
assert set(dict(sources(nested, ["root"]))) == {"root/package.blood", "root/core/x.blood"}
assert set(dict(sources(nested, ["root/other"]))) == {"root/other/package.blood", "root/other/deep/x.blood"}
# The optional child is deliberately outside the checkout's development registry.
graph["character"] = dict(path="packages/physics/character", version="0.1.0",
                          deps=["physics"], caps=[], allow_ffi=False)
graph["physical_pose"] = dict(path="packages/physics/rig", version="0.1.0",
                              deps=["animation", "bloodshot", "physics"], caps=[], allow_ffi=False)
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
assert set(json.loads((stage / "controller/sdk.lock.json").read_text())["hosts"]) == {"physics"}
# Adapter requests are repeatable, order-independent and audited as part
# of the selection. Keep the plain --package gfx path backward compatible.
expected = set(public_shaders(tracked)).union(GFX_ADAPTERS["effects"])
for name, paths in {**GFX_ADAPTERS, "shaders":expected}.items():
    target = stage / ("gfx-" + name)
    flags = ["--package", "gfx", "--gfx-adapter", name]
    subprocess.run([sys.executable, sdk, extended, "--install", target, *flags],
                   check=True, stdout=subprocess.DEVNULL)
    lock = json.loads((target / "sdk.lock.json").read_text())
    assert lock["gfx_adapters"] == [name]
    assert set(lock["hosts"]["gfx"]) == set(paths)
    assert all((target / path).is_file() for path in paths)
    assert set(lock["packages"]) == {"gfx"}
mixed = stage / "gfx-combined"
flags = ["--package", "gfx", "--gfx-adapter", "commands", "--gfx-adapter", "post"]
subprocess.run([sys.executable, sdk, extended, "--install", mixed, *flags],
               check=True, stdout=subprocess.DEVNULL)
checked = subprocess.check_output([sys.executable, sdk, extended, "--audit", mixed,
                                   *flags[:2], *flags[-2:], *flags[2:]])
assert json.loads(checked)["gfx_adapters"] == ["commands", "post"]
for source, options in [(extended, ["--audit", mixed, *flags[:-2]]),
                        (extended, ["--install", stage / "wrong-root", "--package", "assets",
                                    "--gfx-adapter", "mesh"]),
                        (archive, ["--install", stage / "portable-host", *flags]),
                        (stage / "invalid-pack.tar.gz", ["--gfx-adapter", "mesh"])]:
    failure = subprocess.run([sys.executable, sdk, source, *options], capture_output=True, text=True)
    assert failure.returncode and "error:" in failure.stderr, failure
install(extended, "scene", ["physics", "animation", "gfx"])
scene = stage / "scene"
assert not (scene / "packages/physics/rig").exists()
assert not (scene / "packages/physics/character").exists()
assert (scene / "backends/physics-rapier/Cargo.lock").is_file()
assert (scene / "backends/gfx-wgpu/triangle.h").is_file()
assert not (scene / "packages/audio").exists()
assert not (scene / "packages/nav").exists()
assert (scene / "backends/gfx-wgpu/list.h").is_file()
assert (scene / "backends/gfx-wgpu/commands.h").is_file()
assert (scene / "backends/gfx-web/commands.js").is_file()
assert (scene / "backends/gfx-web/readback.js").is_file()
for path in ("backends/gfx-wgpu/lit.h", "backends/gfx-wgpu/post.h",
             "backends/gfx-web/post.js", "backends/gfx-web/mesh.wgsl", "packages/gfx/shadow.wgsl"):
    assert (scene / path).is_file()
for path in [*EFFECTS, EFFECT_RECORD]:
    assert (scene / path).is_file()
    assert not (stage / "web-sound" / path).exists()
    assert not (stage / "ordinary" / path).exists()
assert subprocess.check_output([sys.executable, scene / "packages/gfx/extract_particles.py"]) == (
    scene / "packages/gfx/particles.blood").read_bytes()
assert (scene / "backends/gfx-web/lit.js").is_file()
assert (scene / "backends/gfx-web/lit.wgsl").is_file()
audit = [sys.executable, sdk, extended, "--audit", scene, "--package", "animation",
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
# New public shader names work without consulting the reader's checkout.
new = "packages/gfx/test_pass.wgsl"
assert shader_sources(b"100644 blob x\t"+new.encode()+b"\0") == [new]
future = hosts({**changed,new:b"// public"})["gfx"]
assert new in adapters_for(future)["shaders"] and new not in adapters_for(future)["outline"]
for entry in (b"120000 blob x\tpackages/gfx/link.wgsl", b"100644 blob x\tpackages/gfx/a/b.wgsl",
              b"100644 blob x\tpackages/gfx/../escape.wgsl", b"100644 blob x\tpackages/gfx/Bad.wgsl"):
    try:
        shader_sources(entry)
    except ValueError:
        pass
    else:
        raise AssertionError(f"invalid shader entry accepted: {entry}")
without_outline = {k:v for k,v in changed.items() if k != "packages/gfx/outline.wgsl"}
try:
    hosts(without_outline)
except ValueError as error:
    assert "incomplete outline" in str(error)
else:
    raise AssertionError("missing outline accepted")
without_outline.pop("packages/gfx/outline.blood")
assert "packages/gfx/outline.wgsl" not in hosts(without_outline)["gfx"]
# A previous format 2 kit with no bloom sources is still usable. Partial
# chains cannot be assembled, including a missing shared grade dependency.
assert {*BLOOM, LINEAR} <= set(public_shaders(tracked))
graded = changed.copy()
graded.pop(LINEAR)
graded["packages/gfx/bloom.blood"] = b""
old = hosts(graded)["gfx"]
assert set(adapters_for(old)["bloom"]) == {*BLOOM, "packages/gfx/shadow.wgsl"}
before_bloom = {key: value for key, value in graded.items() if key not in BLOOM}
assert not set(BLOOM).intersection(hosts(before_bloom)["gfx"])
for path in GFX_ADAPTERS["bloom"]:
    partial = changed.copy()
    partial.pop(path)
    try:
        hosts(partial)
    except ValueError as error:
        assert "incomplete" in str(error)
    else:
        raise AssertionError(f"missing {path} accepted")
    assert (scene / path).is_file() and not (stage / "ordinary" / path).exists()
legacy = changed.copy()
for path in [*EFFECTS, EFFECT_RECORD]:
    legacy.pop(path)
    partial = changed.copy()
    partial.pop(path)
    try:
        hosts(partial)
    except ValueError as error:
        assert "incomplete effects host" in str(error)
    else:
        raise AssertionError(f"missing effects source {path} accepted")
assert "packages/gfx/shadow.wgsl" in hosts(legacy)["gfx"]
for path in EFFECT_INPUTS:
    try:
        hosts({**changed, path: changed[path] + b"// modified"})
    except ValueError as error:
        assert "effects provenance mismatch" in str(error)
    else:
        raise AssertionError(f"changed input {path} accepted")
queries = {k: v for k, v in changed.items() if k not in NAV_RECIPES}
assert set(hosts(queries)["nav_web"]) == set(hosts(changed)["nav_web"]) - set(NAV_RECIPES)
for adapter, path in [*(("nav_web", path) for path in NAV_RECIPES),
                      ("nav_web", "backends/nav-web/package-lock.json"),
                      ("platform_native", "backends/platform-native/files_windows.h"),
                      ("audio_sdl", "backends/audio-sdl/queue.c"),
                      ("platform_web", "backends/platform-web/host.js")]:
    partial = changed.copy()
    partial.pop(path)
    try:
        hosts(partial)
    except ValueError as error:
        assert f"incomplete {adapter} adapter" in str(error)
    else:
        raise AssertionError(f"missing {path} accepted")
partial = changed.copy()
partial.pop("backends/gfx-web/readback.js")
try:
    hosts(partial)
except ValueError as error:
    assert "unpackaged graphics import" in str(error)
else:
    raise AssertionError("missing readback adapter accepted")
for suffix in ("js", "wgsl"):
    partial = changed.copy()
    partial.pop("backends/gfx-web/lit." + suffix)
    try:
        hosts(partial)
    except ValueError as error:
        assert "incomplete graphics host" in str(error)
    else:
        raise AssertionError("incomplete lit adapter accepted")
# Retain archives from before the lit adapter was an option.
partial.pop("backends/gfx-web/lit.js")
try:
    hosts(partial)
except ValueError as error:
    assert "lit.wgsl" in str(error)
else:
    raise AssertionError("missing embedded lit shader accepted")
partial.pop("backends/gfx-wgpu/lit.h")
assert "backends/gfx-web/lit.js" not in hosts(partial)["gfx"]
# Adding a new shader to a complete archive and recomputing only the outer
# checksum must fail against the original source lock.
for folder, root, name, extra in [
        ("unlocked", "gfx", new, b"// unexpected shader"),
        ("drift", "physics", "backends/physics-rapier/Cargo.lock", b"# drift")]:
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
    graph, ["headless", "bs_scene", "bs_math", "platform", "input", "gfx", "assets", "animation", "bloodsport.audio", "bbox3d"])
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
    rejected = subprocess.run([sys.executable, sdk, bad, "--inventory"], capture_output=True, text=True)
    assert rejected.returncode and message in rejected.stderr and not rejected.stdout
    assert not (stage / "bad").exists()
graph["input"]["deps"].append("bs_world")
try:
    check(graph)
except ValueError as error:
    assert "optional component" in str(error)
else:
    raise AssertionError("unexpected world dependency accepted")
print("Selected dependency closures and kit rejection cases passed")
