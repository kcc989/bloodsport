"""Local Blood program registration, standalone templates and process measurements."""
from io import BytesIO
import hashlib
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

import adapters
import diagnostics
import lifecycle
import portable
import sessions
import scenarios

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ("minimal", "observable", "decisions", "rail", *portable.HOSTS)
CONFIG = "bloodsport.json"

def create(folder, template):
    """Create a browser starter. The Blood program creates the others."""
    if template not in portable.HOSTS:
        raise ValueError("start this template through tools/cli/bloodsport")
    folder.mkdir(parents=True)
    print(json.dumps(populate(folder, template)))


def populate(folder, template, archive=None):
    if template not in portable.HOSTS:
        return populate_from_kit(folder, template, archive)
    app = folder / "app"
    app.mkdir()
    if archive:
        import kit
        deps = [kit.sdk.PACKAGES["gfx"]]
        if template == "physics":
            deps.extend([kit.sdk.PACKAGES["input"], kit.sdk.HOST_PACKAGES["physics"],
                         kit.sdk.HOST_PACKAGES["platform_web"]])
        members, provenance = kit.install(folder, archive, deps, True)
    dependencies, config = portable.create(folder, template, folder / "sdk" if archive else ROOT)
    if archive:
        config["kit"] = provenance
        dependencies = members
    for dep in ([] if archive else dependencies):
        dest = folder / dep
        dest.mkdir(parents=True)
        for path in (ROOT / dep).iterdir():
            if path.suffix == ".blood" or path.name.startswith("LICENSE"):
                shutil.copyfile(path, dest / path.name)
    return register(folder, dependencies, config)


def populate_from_kit(folder, template, archive):
    """Replace the packages that the Blood starter copied with the kit's packages."""
    import kit
    starter = folder / "starter"
    run = subprocess.run([diagnostics.CLI, "new", starter, "--template", template], capture_output=True, text=True)
    if run.returncode:
        raise ValueError(run.stderr.strip().removeprefix("bloodsport: "))
    config = json.loads(run.stdout)
    dependencies = sorted(path.parent.relative_to(starter).as_posix()
                          for path in starter.rglob("package.blood") if path.parent != starter / "app")
    for name in ("app", "content.json"):
        if (starter / name).exists():
            (starter / name).rename(folder / name)
    shutil.rmtree(starter)
    members, config["kit"] = kit.install(folder, archive, dependencies, False)
    return register(folder, members, config)


def register(folder, dependencies, config):
    members = json.dumps(["app", *dependencies])
    (folder / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + members + ' }\n')
    config["isolated_sources"] = sorted(p.relative_to(folder).as_posix()
                                        for p in folder.rglob("*") if p.is_file())
    (folder / CONFIG).write_text(json.dumps(config, indent=2) + "\n")
    (folder / ".gitignore").write_text(".blood/\nsolver/target/\ntarget/\n")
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
    os.environ["CARGO_TARGET_DIR"] = str(tmp / "cargo")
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


def workload(trace):
    """Summarize the verified warmup outside the timed subprocess samples."""
    streams = {}
    observations = 0
    for tick in trace["ticks"]:
        for row in tick["streams"]:
            observations += 1
            counts = streams.setdefault(row["stream"], dict(samples=0))
            counts["samples"] += 1
            if row["kind"] == "counter":
                value = row["value"]
                counts["min"] = min(counts.get("min", value), value)
                counts["max"] = max(counts.get("max", value), value)
                counts["last"] = value
    return dict(inputs=len(trace["inputs"]), observations=observations, streams=streams)


def benchmark(binary, config, commands, repeats, cwd, case=None):
    """Measure complete processes after warmup, outside compilation and validation."""
    if not 1 <= repeats <= 100:
        raise ValueError("expected 1..100 repetitions")
    name = config["name"]
    verified = None
    metrics = None
    payload = b""
    if commands is not None:
        payload = adapters.request_bytes(commands)
    times = []
    baseline = None
    for i in range(repeats + 1):
        start = time.perf_counter_ns()
        data = subprocess.check_output([binary], input=payload, cwd=cwd)
        elapsed = time.perf_counter_ns() - start
        if not i:
            if commands is not None:
                trace = adapters.read_trace(BytesIO(data), name, commands, 0, None, None, None,
                                            config.get("trace_schema"))
                metrics = workload(trace)
                if case:
                    verified = scenarios.check(config, case, trace)
            baseline = hashlib.sha256(data).hexdigest()
        else:
            if hashlib.sha256(data).hexdigest() != baseline:
                raise ValueError(f"output changed on measured run {i}")
            times.append(elapsed)
    print(json.dumps(dict(name=name, verified=verified, system=platform.platform(), machine=platform.machine(),
                          blood=subprocess.check_output(["blood", "--version"], text=True, cwd=cwd).strip(),
                          scope="native process including startup and stdio",
                          binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                          input_sha256=hashlib.sha256(payload).hexdigest(),
                          stdout_sha256=baseline, samples_ns=times, workload=metrics,
                          stdin_bytes=len(payload), stdout_bytes=len(data),
                          median_ns=statistics.median(times),
                          p95_ns=sorted(times)[(95 * len(times) - 1) // 100])))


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
    name = config["name"]

    def unsupported(message):
        return diagnostics.failure("unsupported_capability", message, protocol=config["protocol"])

    if args.command == "seek" and config["protocol"] == portable.PROTOCOL:
        import seek_physics
        return seek_physics.run(args, config)
    if args.command == "seek" and args.build:
        raise unsupported("--build requires a physics project")
    if args.command == "seek" and (config["protocol"] != adapters.FORMAT
                                   or "search" not in config or "trace_schema" not in config):
        raise unsupported("expected registered actions and observations in a v2 project")
    if args.command == "describe":
        print(json.dumps(config))
        return
    if args.command == "doctor":
        return portable.doctor(config, folder)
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
    if args.command == "build":
        dest = args.output.absolute()
        if dest.exists() or dest.is_symlink():
            raise ValueError("output must be a new directory")
        if web:
            portable.build(folder, config, tmp / "build", args.target == "native")
        else:
            if args.target == "web":
                raise diagnostics.failure("unsupported_host", "program requires native stdio", supported="native")
            (tmp / "build").mkdir()
            subprocess.run(["blood", "build", config["entry"], "-o", tmp / "build" / name],
                           cwd=folder, check=True, stdout=sys.stderr)
        shutil.copytree(tmp / "build", dest)
        print(json.dumps(dict(output=str(dest))))
        return
    if web and args.command != "check":
        if args.command == "test" and not args.scenario:
            return portable.build(folder, config, tmp / "tests", native=True, tests=True)
        if args.command != "run" or args.inputs or args.live or args.record:
            raise unsupported("web host supports check, test, build and interactive run")
        if args.timeout_ms:
            raise unsupported("use audit --backend web for bounded browser trials")
        portable.build(folder, config, tmp / "web")
        return portable.serve(tmp / "web", args.port, folder / "web/content.json" if "reload" in config else None)
    case = getattr(args, "scenario", None)
    if case and (config["protocol"] != adapters.FORMAT or getattr(args, "inputs", None)):
        raise ValueError("scenario requires an observable project and supplies its own inputs")
    if case:
        inputs = scenarios.select(config, case)["inputs"]
    if args.command in ("check", "test") and not case:
        subprocess.run(["blood", args.command], cwd=folder, check=True)
        return
    if getattr(args, "adapter", None) or getattr(args, "example", None):
        raise ValueError("project supplies its own entry point")
    binary = (tmp / "program").resolve()
    subprocess.run(["blood", "build", config["entry"], "-o", binary], check=True,
                   cwd=folder, stdout=sys.stderr)
    if config["protocol"] == "native":
        if args.command == "bench":
            if args.inputs:
                raise ValueError("native benchmark takes no input file")
            return benchmark(binary, config, None, args.repeat, folder)
        if args.command != "run" or args.record or args.live or args.inputs:
            raise unsupported("this program exposes no replay or inspection hooks")
        if args.timeout_ms:
            with lifecycle.trial([binary], b"", folder, lifecycle.Progress(args.timeout_ms)) as lines:
                for line in lines:
                    sys.stdout.buffer.write(line)
        else:
            subprocess.run([binary], cwd=folder, check=True)
        return
    if args.command == "seek":
        import seek
        return seek.run(args, config, binary)
    if args.command in ("session", "fuzz"):
        if name in ("custom-world", "platformer", "dispatch"):
            raise ValueError("project name collides with a built-in")
        if "trace_schema" not in config or ("reload" if args.command == "session" else "fuzz") not in config:
            raise unsupported("project must register a trace schema and the requested capability")
        if args.command == "session":
            return sessions.session(args, config, binary)
        return sessions.fuzz(args, config, binary)
    if args.command == "test":
        return scenarios.run_case(config, case, binary, args.record, args.on_failure, args.evidence, cwd=folder)
    if args.command == "bench":
        if not case:
            inputs = json.loads(args.inputs.read_text()) if args.inputs else config["inputs"]
        if inputs is None:
            raise ValueError("expected an array of commands")
        return benchmark(binary, config, inputs, args.repeat, folder, case)
    return config, binary
