"""Local Blood program registration and browser templates."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import adapters
import diagnostics
import portable
import scenarios

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ("minimal", "observable", "decisions", "rail", *portable.HOSTS)
CONFIG = "bloodsport.json"

def populate(folder, template, archive):
    """Create a Blood starter, and take its packages and browser files from the kit."""
    import kit
    starter = folder / "starter"
    run = subprocess.run([diagnostics.CLI, "new", starter, "--template", template], capture_output=True, text=True)
    if run.returncode:
        raise ValueError(run.stderr.strip().removeprefix("bloodsport: "))
    config = json.loads(run.stdout)
    dependencies = sorted(path.parent.relative_to(starter).as_posix()
                          for path in starter.rglob("package.blood") if path.parent != starter / "app")
    if template == "physics":
        dependencies.remove("packages/bbox3d")  # The physics package brings its solver.
    for name in ("app", "web", "content.json"):
        if (starter / name).exists():
            (starter / name).rename(folder / name)
    shutil.rmtree(starter)
    web = template in portable.HOSTS
    if template == "physics":
        dependencies.append(kit.sdk.FFI_PACKAGES["platform_web"])
    members, config["kit"] = kit.install(folder, archive, dependencies, web)
    if web:
        kit_files(folder, template == "physics")
    return register(folder, members, config)


def kit_files(folder, physics):
    sdk, web = folder / "sdk", folder / "web"
    sources = ["backends/gfx-web/triangle.js", *["vendor/bloodshot/" + name for name in (
        "LICENSE", "THIRD-PARTY-NOTICES.md", "src/linux/geometry.wgsl.inc")]]
    if physics:
        sources.append("backends/platform-web/host.js")
        shutil.copy(sdk / "packages/bbox3d/reuse.json", web / "solver-reuse.json")
        shutil.copyfile(Path(__file__).with_name("portable_build.py"), folder / "build.py")
    else:
        manifest = folder / "app/package.blood"
        manifest.write_text(manifest.read_text().replace("../packages/", "../sdk/packages/"))
    for name in sources:
        shutil.copy(sdk / name, web)
    pins = dict(line.split("=", 1) for line in (sdk / "vendor/bloodshot.lock").read_text().splitlines())
    (web / "SOURCE.txt").write_text(f"geometry.wgsl.inc from Bloodshot src/linux at {pins['revision']}\n")


def register(folder, dependencies, config):
    members = json.dumps(["app", *dependencies])
    (folder / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + members + ' }\n')
    config["isolated_sources"] = sorted(p.relative_to(folder).as_posix()
                                        for p in folder.rglob("*") if p.is_file())
    (folder / CONFIG).write_text(json.dumps(config, indent=2) + "\n")
    (folder / ".gitignore").write_text(".blood/\ntarget/\n")
    return config


def isolate(folder, tmp):
    root = folder.resolve(strict=True)
    target = tmp / "isolated"
    if (root / CONFIG).is_symlink():
        raise ValueError("expected a local project manifest")
    data = registration(root)
    sources = data.get("isolated_sources")
    if (not isinstance(sources, list) or not 1 <= len(sources) <= 4096
            or "workspace.blood" not in sources or CONFIG in sources):
        raise ValueError("register 1..4096 isolated_sources including workspace.blood")
    target.mkdir()
    total = 0
    for name in [CONFIG, *sources]:
        if type(name) is not str:
            raise ValueError("invalid source name")
        relative = Path(name)
        path = root / relative
        if (relative.is_absolute() or relative.as_posix() != name or not relative.parts
                or any(part.startswith(".") for part in relative.parts)
                or path.resolve() != path or not path.is_file()):
            raise ValueError(f"only regular relative project files can be isolated: {name}")
        total += path.stat().st_size
        if total > 128 * 1024 * 1024:
            raise ValueError("isolated project exceeds 128 MiB")
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    return target


def registration(folder):
    data = json.loads((folder / CONFIG).read_text())
    if data["protocol"] == portable.PROTOCOL:
        if (not all(re.fullmatch(r"[A-Za-z][a-zA-Z0-9_]*", data[k])
                    for k in ("name", "entry", "module")) or type(data["solver"]) is not bool):
            raise ValueError("invalid host registration")
        return data
    if (not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", data["name"])
            or not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", data["entry"])
            or data["protocol"] not in ("native", adapters.FORMAT)):
        raise ValueError("invalid local program registration")
    if "max_inputs" in data and (type(data["max_inputs"]) is not int or not 1 <= data["max_inputs"] <= 100000):
        raise ValueError("expected max_inputs in 1..100000")
    if "trace_schema" in data:
        if data["protocol"] != adapters.FORMAT:
            raise ValueError("trace schema requires an observable project")
        with diagnostics.schema_errors():
            scenarios.validate_schema(data["trace_schema"])
    if "scenarios" in data and "trace_schema" not in data:
        raise ValueError("scenarios require a trace schema")
    return data


def prepare(args, tmp):
    if args.command == "audit":
        import audit
        try:
            raise SystemExit(audit.run(args, tmp))
        except (ValueError, TypeError, KeyError, OSError, ImportError, RecursionError,
                subprocess.SubprocessError) as err:
            diagnostics.error(err)
            print(f"bloodsport audit: {err}", file=sys.stderr)
            raise SystemExit(2)
    folder = args.project.resolve(strict=True)
    config = registration(folder)

    def unsupported(message):
        return diagnostics.failure("unsupported_capability", message, protocol=config["protocol"])

    if args.command == "seek" and config["protocol"] == portable.PROTOCOL:
        import seek_physics
        return seek_physics.run(args, config)
    web = config["protocol"] == portable.PROTOCOL
    if args.command == "live":
        if not web or "inspector" not in config or "reload" not in config:
            raise unsupported("expected inspector and reload registrations")
        import live
        return live.run(args, folder, config, tmp)
    if args.command == "reproduce":
        if not web or "explorer" not in config:
            raise unsupported("project requires a browser explorer registration")
        import reproduce
        raise SystemExit(reproduce.run(args, folder, config, tmp))
    if args.command == "explore":
        if not web or "explorer" not in config:
            raise unsupported("project requires a browser explorer registration")
        import explorer
        raise SystemExit(explorer.main(args, folder, config, tmp))
    raise ValueError("start this command through tools/cli/bloodsport")
