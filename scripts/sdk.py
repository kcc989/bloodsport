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
            "bs_math": "packages/math", "bs_scene": "packages/scene",
            "headless": "backends/headless", "bbox3d": "packages/bbox3d"}
EXTRAS = {"bs_" + name: "extras/" + name for name in ("clock", "action", "replay", "world")}
EXTRAS["bs_inspector"] = "tools/inspector"
REPLAY_LICENSE = "extras/replay/LICENSE.bloodshot"
PUBLIC = set(PACKAGES) - {"bloodshot", "audio"}
MEMBERS = list(PACKAGES.values())
NOTICES = [f"vendor/{name}/{file}" for name in ("blood", "bloodshot")
           for file in ("LICENSE", "THIRD-PARTY-NOTICES.md")]
NOTICES += ["vendor/bloodshot.lock", "packages/audio/LICENSE", "packages/audio/reuse.json",
            "backends/bloodshot-core/sources.sha256", "vendor/patches/scalar.patch",
            "packages/bbox3d/LICENSE", "packages/bbox3d/THIRD-PARTY-NOTICES.md", "packages/bbox3d/reuse.json"]


NAV_RECIPES = ["backends/nav-web/recipe.mjs", "backends/nav-web/prepare-generator.py"]
PACKAGE_ADAPTERS = {
    "platform_native": ["backends/platform-native/" + name for name in
                        ("window.c", "window.h", "files.c", "files.h", "files_windows.h",
                         "windows_path.h", "project_read.h", "replace_posix.h",
                         "adapter.h", "surface.h", "BLOODSHOT-LICENSE")],
    "audio_sdl": ["backends/audio-sdl/queue.c", "backends/audio-sdl/reuse.json"],
    "nav_web": ["backends/nav-web/" + name for name in
                ("host.mjs", "package.json", "package-lock.json", "reuse.json")] + NAV_RECIPES,
    "platform_web": ["backends/platform-web/host.js"],
}
FFI_PACKAGES = {"platform_native": "backends/platform-native", "audio_sdl": "backends/audio-sdl",
                "physics": "packages/physics", "bloodsport.nav": "packages/nav",
                "nav_web": "backends/nav-web", "platform_web": "backends/platform-web"}
HOST_PACKAGES = {**FFI_PACKAGES, "character": "packages/physics/character",
                 "physical_pose": "packages/physics/rig"}
COMBINED = {"sensing": "packages/physics/sensing"}
SELECTABLE = PUBLIC | HOST_PACKAGES.keys() | EXTRAS.keys() | COMBINED.keys()
NAV = ["packages/nav/" + name for name in ("detour.cpp", "avoidance.cpp", "build.sh",
       "reuse.json", "bake.hpp", "snapshot.hpp", "package.web")]
NAV += ["backends/nav-web/build-steering.sh", "backends/nav-web/steering.mjs"]
AUDIO_WEB = ["backends/audio-web/" + name for name in
             ("output.mjs", "output.d.mts", "pcm16.mjs", "pcm16.d.mts", "queue-processor.mjs")]
SOLVER = "backends/physics-rapier"
TRIANGLE = ["backends/gfx-web/triangle.js", "backends/gfx-wgpu/triangle.h",
            "backends/gfx-wgpu/capture.h", "vendor/bloodshot/src/linux/compute_instance.h",
            "vendor/bloodshot/src/linux/geometry.wgsl.inc"]
INDEXED = ["backends/gfx-web/list.js", "backends/gfx-web/list.wgsl",
           "backends/gfx-wgpu/list.h", "backends/gfx-wgpu/resources.h"]
LIT = ["backends/gfx-web/lit.js", "backends/gfx-web/lit.wgsl"]
MESH = ["backends/gfx-web/mesh.js", "backends/gfx-web/mesh.wgsl"]
POST = ["backends/gfx-web/post.js", "backends/gfx-wgpu/post.h"]
LIT_NATIVE = ["backends/gfx-wgpu/lit.h"]
SHADOW = ["packages/gfx/shadow.wgsl"]
BLOOM = ["packages/gfx/bloom" + suffix + ".wgsl"
         for suffix in ("", "_extract", "_reduce", "_expand", "_grade")]
LINEAR = "packages/gfx/bloom_linear.wgsl"
EFFECT_INPUTS = ["vendor/bloodshot/src/" + path for path in
                 ("sim/particles/system.blood", "sim/particles/particles_tests.blood",
                  "core/luma.blood", "mac/shaders/particle.metal.inc")]
EFFECT_RECORD = "packages/gfx/effects.sources.json"
EFFECTS = ["packages/gfx/particles.wgsl", "packages/gfx/decal.wgsl",
           "packages/gfx/extract_particles.py", *EFFECT_INPUTS]
TEXTURE = "packages/assets/cook_texture.py"
COMMANDS = ["backends/gfx-web/commands.js", "backends/gfx-wgpu/commands.h"]
# A Blood package that needs bgpu's packages beside it. It is not a workspace member here,
# and an install gets it only when it names the adapter.
NATIVE = ["backends/gfx-native/" + name for name in (
    "package.blood", "capture.blood", "commands.blood", "list.blood", "post.blood", "triangle.blood", "build.sh")]
GRAPHICS = (INDEXED, COMMANDS, LIT, MESH, POST, LIT_NATIVE, NATIVE, SHADOW, BLOOM)
READBACK = "backends/gfx-web/readback.js"
CAPTURE = ["backends/gfx-wgpu/capture.h", "vendor/bloodshot/src/linux/compute_instance.h"]
GFX_ADAPTERS = {
    "triangle": TRIANGLE,
    "commands": [*COMMANDS, READBACK, *CAPTURE],
    "native": NATIVE,
    "indexed": [*INDEXED, *CAPTURE],
    "lit": [*LIT, *LIT_NATIVE, "backends/gfx-wgpu/resources.h", *CAPTURE],
    "mesh": MESH,
    "post": [*POST, READBACK, *CAPTURE],
    "bloom": [*BLOOM, LINEAR, *SHADOW],
    "outline": ["packages/gfx/outline.wgsl", *SHADOW],
    "effects": [*EFFECTS, EFFECT_RECORD, *SHADOW],
}
RUST = [f"{SOLVER}/{name}" for name in ("Cargo.toml", "Cargo.lock", "reuse.json", "src/lib.rs")]


def public_shaders(paths):
    """Only flat, portable names under the SDK's public shader directory."""
    names = sorted(p for p in paths if p.startswith("packages/gfx/") and p.endswith(".wgsl"))
    for path in names:
        if not re.fullmatch(r"packages/gfx/[a-z][a-z0-9_-]*[.]wgsl", path):
            raise ValueError(f"invalid public shader path: {path}")
    return names


def shader_sources(tree):
    """Inspect NUL-delimited git ls-tree records from the pinned revision."""
    paths = []
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        header, raw = entry.split(b"\t", 1)
        if not raw.endswith(b".wgsl"):
            continue
        if not header.startswith(b"100644 blob "):
            raise ValueError(f"expected a regular shader source: {raw!r}")
        paths.append(raw.decode())
    return public_shaders(paths)


def adapters_for(available):
    registry = GFX_ADAPTERS.copy()
    # Original format 2 bloom kits only had the graded output.
    if LINEAR not in available:
        registry["bloom"] = [*BLOOM, *SHADOW]
    # Derive from the validated archive, never the installing checkout.
    shaders = public_shaders(available)
    if shaders:
        if EFFECT_RECORD in available:
            shaders = sorted(set(shaders).union(registry["effects"]))
        registry["shaders"] = shaders
    return registry


def hosts(files):
    """Describe only the explicit native/WASM source adapters in format 2."""
    rust = sorted(set(RUST) | {name for name in files if name.startswith(SOLVER + "/src/")
                              and name.endswith(".rs")})
    # Earlier format 2 archives shipped only the triangle adapter. Each
    # later family is optional as a unit, so partial source lists fail.
    graphics = TRIANGLE.copy()
    for family in GRAPHICS:
        if any(p in files for p in family):
            missing = set(family).difference(files)
            if missing:
                raise ValueError(f"incomplete graphics host: {sorted(missing)}")
            graphics.extend(family)
    if BLOOM[0] in files and SHADOW[0] not in files:
        raise ValueError("incomplete bloom host: missing shared shadow shader")
    if LINEAR in files:
        if BLOOM[0] not in files:
            raise ValueError("incomplete linear bloom host: missing filter shaders")
        graphics.append(LINEAR)
    elif b"pub fn bloom_compose(" in files.get("packages/gfx/bloom.blood", b""):
        raise ValueError("incomplete linear bloom host: missing composition shader")
    if any(path in files for path in [*EFFECTS, EFFECT_RECORD]):
        missing = {*EFFECTS, EFFECT_RECORD, *SHADOW}.difference(files)
        if missing:
            raise ValueError(f"incomplete effects host: {sorted(missing)}")
        metadata = json.loads(files[EFFECT_RECORD])
        pins = dict(line.split("=", 1) for line in files["vendor/bloodshot.lock"].decode().splitlines())
        expected = {"vendor/bloodshot/" + item["path"]: item["sha256"]
                    for item in metadata["components"]}
        if (metadata["revision"] != pins["revision"] or metadata["license"] != pins["license"]
                or metadata["upstream"] != pins["source"].removesuffix(".git")
                or metadata["notices"] != ["vendor/bloodshot/LICENSE", "vendor/bloodshot/" + pins["notices"]]
                or any(path not in files for path in metadata["notices"])
                or expected != {path: hashlib.sha256(files[path]).hexdigest() for path in EFFECT_INPUTS}):
            raise ValueError("effects provenance mismatch")
        graphics.extend([*EFFECTS, EFFECT_RECORD])
    if "packages/gfx/outline.blood" in files or "packages/gfx/outline.wgsl" in files:
        if set(GFX_ADAPTERS["outline"]).difference(files):
            raise ValueError("incomplete outline host: missing outline or shadow shader")
    graphics.extend(sorted(set(public_shaders(files)).difference(graphics)))
    groups = {"gfx": graphics, "physics": rust}
    for key, paths in PACKAGE_ADAPTERS.items():
        # Older host kits include steering.mjs without the query adapter.
        if FFI_PACKAGES[key] + "/package.blood" in files:
            # Format 2 originally supported browser queries without recipe baking.
            if key == "nav_web" and not any(path in files for path in NAV_RECIPES):
                paths = [path for path in paths if path not in NAV_RECIPES]
            missing = set(paths).difference(files)
            if missing:
                raise ValueError(f"incomplete {key} adapter: {sorted(missing)}")
            groups[key] = paths
    if TEXTURE in files:
        groups["assets"] = [TEXTURE]
    if any(p in files for p in AUDIO_WEB):
        groups["bloodsport.audio"] = AUDIO_WEB
    if "packages/nav/package.blood" in files or any(p in files for p in NAV):
        groups["bloodsport.nav"] = NAV
    if READBACK in files:
        graphics.append(READBACK)
    check_graphics(files, graphics)
    return {key: {path: hashlib.sha256(files[path]).hexdigest() for path in paths}
            for key, paths in groups.items()}


def check_graphics(files, graphics):
    # Check sibling ES imports against the explicit source list, including
    # archives made before command readback was a separate module.
    filenames = {Path(path).name for path in graphics}
    for path in graphics:
        if path.endswith(".h"):
            for source in re.findall(r'^\s*#(?:include|embed)\s+"([^"]+)"', files[path].decode(), re.M):
                if source not in filenames:
                    raise ValueError(f"unpackaged graphics header dependency: {path} requires {source}")
        if path.endswith(".js"):
            for source in re.findall(r"""(?:from|import)\s*["']\./([^"']+)["']""", files[path].decode()):
                if "backends/gfx-web/" + source not in graphics:
                    raise ValueError(f"unpackaged graphics import: {path} requires {source}")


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
            if graph[name]["path"] != expected or graph[name]["allow_ffi"] != (name in FFI_PACKAGES):
                raise ValueError(f"unexpected source or FFI requirement for {name}")
        return graph


def hashes(files):
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                   for name, data in sorted(files.items())).encode()


def sources(files, members):
    """A nested manifest starts a new package even when its parent is selected."""
    selected = set(members)
    for name, data in files.items():
        if not name.endswith(".blood"):
            continue
        for directory in Path(name).parents:
            if (directory / "package.blood").as_posix() in files:
                if directory.as_posix() in selected:
                    yield name, data
                break


def read_kit(archive):
    """Validate the archive, host source lock and compiler-derived package graph."""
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
    # Early kits predate these packages.
    packages = {key: path for key, path in PACKAGES.items()
                if key not in ("bs_math", "bs_scene", "headless", "bbox3d") or path + "/package.blood" in files}
    if not isinstance(lock, dict) or lock.get("format") not in (1, 2):
        raise ValueError("incompatible kit format")
    if any(path + "/package.blood" in files for path in EXTRAS.values()):
        if REPLAY_LICENSE not in files:
            raise ValueError("missing replay license")
        # The first optional kits predate the independent trace writer.
        packages.update({key: path for key, path in EXTRAS.items()
                         if key != "bs_inspector" or path + "/package.blood" in files})
    if lock["format"] == 2:
        for name, path in HOST_PACKAGES.items():
            # Early archives could contain an unregistered nested manifest.
            if name in ("character", "physical_pose") and name not in lock.get("packages", {}):
                continue
            if name == "physics" or path + "/package.blood" in files:
                packages[name] = path
        for name, path in COMBINED.items():
            if path + "/package.blood" in files:
                packages[name] = path
        if lock.get("hosts") != hosts(files):
            raise ValueError("host source lock mismatch")
    if (lock.get("toolchain") != VERSION
            or files["workspace.blood"] != workspace(list(packages.values()))
            or not isinstance(lock.get("revision"), str)
            or not re.fullmatch("[0-9a-f]{40}", lock["revision"])):
        raise ValueError("incompatible kit format or Blood version")
    graph = describe(files, packages)
    if graph != lock["packages"]:
        raise ValueError("kit graph differs from compiler metadata")
    return files, lock


def inventory(archive):
    """Describe the supplied revision without installing any packages."""
    _, lock = read_kit(archive)
    graph = lock["packages"]
    hosts_present = lock.get("hosts", {}) if lock["format"] == 2 else {}
    gfx_files = hosts_present.get("gfx", {}).keys()
    return dict(format=lock["format"], revision=lock["revision"], toolchain=lock["toolchain"],
                packages=graph, selectable=sorted(SELECTABLE.intersection(graph)),
                hosts=sorted(hosts_present),
                gfx_adapters=sorted(name for name, paths in adapters_for(gfx_files).items()
                                    if set(paths) <= gfx_files))


def install(archive, dest, names, gfx_adapters=None):
    """Install into a new directory only. Never rewrite the caller's workspace."""
    if dest.exists() or dest.is_symlink():
        raise ValueError(f"destination already exists: {dest}")
    files, lock = read_kit(archive)
    graph = lock["packages"]
    if lock["format"] == 2 and not names:
        raise ValueError("host kits require explicit --package selection")
    roots = sorted(set(names or PUBLIC.intersection(graph)))
    if set(roots) - graph.keys():
        missing = sorted(set(roots) - graph.keys())
        options = []
        if (EXTRAS.keys() | COMBINED.keys()).intersection(missing):
            options.append("--with-extras")
        if (HOST_PACKAGES.keys() | COMBINED.keys()).intersection(missing):
            options.append("--with-hosts")
        advice = "with " + " ".join(options) if options else "from a newer checkout"
        raise ValueError(f"package unavailable in this kit: {missing}. Repack {advice}")
    chosen = resolve(graph, roots)
    members = [info["path"] for info in chosen.values()]
    selected = {name: files[name] for name in NOTICES + ["SOURCE.txt"]
                if not name.startswith(("packages/", "backends/"))
                or name.startswith(tuple(m + "/" for m in members))}
    selected.update(sources(files, members))
    if "bs_replay" in chosen:
        selected[REPLAY_LICENSE] = files[REPLAY_LICENSE]
    if gfx_adapters:
        if "gfx" not in roots or "gfx" not in lock.get("hosts", {}) or lock["format"] != 2:
            raise ValueError("--gfx-adapter requires --package gfx and a --with-hosts archive")
        lock["gfx_adapters"] = sorted(set(gfx_adapters))
        available = lock["hosts"]["gfx"]
        registry = adapters_for(available)
        if set(gfx_adapters).difference(registry):
            raise ValueError("graphics shaders unavailable in this kit")
        paths = {path for name in gfx_adapters for path in registry[name]}
        if paths - available.keys():
            raise ValueError(f"graphics sources unavailable in this kit: {sorted(paths - available.keys())}")
        check_graphics(files, paths)
        lock["hosts"]["gfx"] = {path: available[path] for path in sorted(paths)}
    elif "gfx" in lock.get("hosts", {}):
        # Without bgpu's packages, this one would stop the caller's workspace from compiling.
        lock["hosts"]["gfx"] = {path: digest for path, digest in lock["hosts"]["gfx"].items() if path not in NATIVE}
    if "hosts" in lock and lock["format"] == 2:
        lock["hosts"] = {key: paths for key, paths in lock["hosts"].items() if key in chosen}
        for paths in lock["hosts"].values():
            selected.update({path: files[path] for path in paths})
    lock.update(packages=chosen, requested=roots, archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
    selected["sdk.lock.json"] = json.dumps(lock, sort_keys=True, indent=2).encode() + b"\n"
    selected["SHA256SUMS"] = hashes(selected)
    dest.mkdir()
    for name, data in selected.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return [f"{dest.name}/{member}" for member in members]


def audit(archive, dest, names, gfx_adapters=None):
    """Compare installed sources and graph to a fresh selection from a trusted archive."""
    if not dest.is_dir() or dest.is_symlink():
        raise ValueError("expected an installed SDK directory")
    with tempfile.TemporaryDirectory() as stage:
        expected = Path(stage) / "sdk"
        install(archive, expected, names, gfx_adapters)
        paths = {p.relative_to(expected) for p in expected.rglob("*") if p.is_file()}
        for p in dest.rglob("*"):
            if p.is_symlink() or (not p.is_dir() and p.relative_to(dest) not in paths):
                raise ValueError(f"unexpected installation entry: {p.relative_to(dest)}")
        for path in sorted(paths):
            target = dest / path
            if not target.is_file() or target.read_bytes() != (expected / path).read_bytes():
                raise ValueError(f"installed source or lock differs: {path}")
        print((expected / "sdk.lock.json").read_text(), end="")


def workspace(members=MEMBERS):
    return ('Workspace { toolchain: "' + VERSION + '", members: ' + json.dumps(members) + ' }\n').encode()


def pack(output, with_hosts=False, with_extras=False):
    revision = git("rev-parse", "HEAD").decode().strip()
    packages = PACKAGES.copy()
    adapters = []
    if with_extras:
        packages.update(EXTRAS)
        adapters.append(REPLAY_LICENSE)
    if with_hosts:
        packages.update(HOST_PACKAGES)
        if with_extras:
            packages.update(COMBINED)
        adapters += [*AUDIO_WEB, *NAV, *EFFECTS, *TRIANGLE, LINEAR, READBACK, TEXTURE, *RUST, SOLVER + "/src"]
        for family in PACKAGE_ADAPTERS.values():
            adapters.extend(family)
        for family in GRAPHICS:
            adapters.extend(family)
        shader_paths = shader_sources(git("ls-tree", "-rz", revision, "packages/gfx"))
        adapters.extend(shader_paths)
        # Browser backends still require explicit JS and WGSL pairs.
        web = git("ls-tree", "-r", "--name-only", revision, "backends/gfx-web").decode().splitlines()
        registered = {p for paths in GFX_ADAPTERS.values() for p in paths}
        missing = {p for p in web if p.endswith(".wgsl")} - (registered & set(adapters))
        if missing:
            raise ValueError(f"register browser shaders with their adapters: {sorted(missing)}")
    members = list(packages.values())
    snapshot = git("archive", "--format=tar", revision, *members, *NOTICES, *adapters)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(snapshot)) as source:
        for entry in source:
            if entry.isfile() and (entry.name.endswith(".blood") or entry.name in NOTICES
                                   or entry.name in adapters or (with_hosts and entry.name.endswith(".rs"))):
                files[entry.name] = source.extractfile(entry).read()
    for required in NOTICES + [m + "/package.blood" for m in members]:
        if required not in files:
            raise ValueError(f"missing {required}")
    # Exclude unregistered child packages from the archive itself.
    blood = dict(sources(files, members))
    # The extractor also needs unregistered, pinned Bloodshot input files.
    files = {name: data for name, data in files.items()
             if not name.endswith(".blood") or name in EFFECT_INPUTS or name in NATIVE}
    files.update(blood)
    if with_hosts:
        if public_shaders(files) != shader_paths:
            raise ValueError("public shaders missing from source snapshot")
        record = json.loads(git("show", f"{revision}:examples/draw/reuse.json"))
        selected = {key: record[key] for key in ("upstream", "revision", "license", "notices")}
        selected["components"] = [item for item in record["components"]
                                  if "vendor/bloodshot/" + item["path"] in EFFECT_INPUTS]
        files[EFFECT_RECORD] = json.dumps(selected, sort_keys=True, indent=2).encode() + b"\n"
    files["workspace.blood"] = workspace(members)
    files["SOURCE.txt"] = (
        f"https://github.com/kcc989/bloodsport/tree/{revision}\n"
        "Local evaluation only. No project-wide redistribution license has been selected.\n"
        "Upstream licenses and notices in vendor/ apply to the corresponding sources.\n"
        "Requires Blood 0.0.25. Run blood check from the workspace root.\n").encode()
    lock = dict(format=1, toolchain=VERSION, revision=revision, packages=describe(files, packages))
    if with_hosts:
        lock.update(format=2, hosts=hosts(files))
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inventory", action="store_true", help="verify and list packaged capabilities as JSON")
    mode.add_argument("--audit", type=Path, help="verify installed sources against archive and selection")
    mode.add_argument("--install", type=Path, help="install from archive into new directory")
    parser.add_argument("--gfx-adapter", action="append", choices=sorted([*GFX_ADAPTERS, "shaders"]),
                        help="select a graphics host family with --package gfx (repeatable)")
    parser.add_argument("--package", action="append", choices=sorted(SELECTABLE))
    parser.add_argument("--with-hosts", action="store_true", help="include Rapier, Detour, browser navigation, platform, audio and graphics adapter sources")
    parser.add_argument("--with-extras", action="store_true", help="include independently selectable clock, action, replay, inspector and world helpers")
    args = parser.parse_args()
    if (args.with_hosts or args.with_extras) and (args.install or args.audit or args.inventory):
        parser.error("--with-hosts and --with-extras are packing options")
    if args.gfx_adapter and not (args.install or args.audit):
        parser.error("--gfx-adapter requires --install or --audit")
    if args.package and not (args.install or args.audit):
        parser.error("--package requires --install or --audit")
    try:
        if args.inventory:
            print(json.dumps(inventory(args.archive), indent=2, sort_keys=True))
        elif args.install:
            print(json.dumps(install(args.archive, args.install, args.package, args.gfx_adapter)))
        elif args.audit:
            audit(args.archive, args.audit, args.package, args.gfx_adapter)
        else:
            pack(args.archive, args.with_hosts, args.with_extras)
    except (KeyError, OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
