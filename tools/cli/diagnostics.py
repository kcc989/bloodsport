"""Optional command outcome. Never intercept application or compiler streams."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import subprocess
import sys

FORMAT = "bloodsport.diagnostics.1"
CLI = Path(__file__).resolve().with_name("bloodsport")
_active = ContextVar("diagnostics", default=None)


def note(code, message, **details):
    result = _active.get()
    if result is not None:
        result.update(code=code, message=message, details=details)


def failure(code, message, **details):
    note(code, message, **details)
    return ValueError(message)


@contextmanager
def schema_errors():
    try:
        yield
    except (TypeError, KeyError, ValueError):
        result = _active.get()
        if result is not None and "code" not in result:
            note("invalid_schema", "Check the registered inputs, typed streams and invariant rules.")
        raise


def error(err):
    current = _active.get()
    if current is None or "code" in current:
        return
    if isinstance(err, subprocess.CalledProcessError):
        tool = Path(err.cmd[0]).name
        if tool in ("blood", "cargo"):
            note("compiler_failed", "See original compiler output on stdout/stderr.",
                 tool=tool, operation=err.cmd[1], tool_exit=err.returncode)
        else:
            note("process_failed", "Child process failed.", tool=tool, tool_exit=err.returncode)
    elif isinstance(err, json.JSONDecodeError):
        note("invalid_json", err.msg, line=err.lineno, column=err.colno)
    elif isinstance(err, FileNotFoundError):
        note("missing_file", str(err), path=err.filename)
    else:
        note("invalid_request", str(err))


def recovery(args, result):
    code, info = result["code"], result["details"]
    project = result.get("project")
    if code in ("missing_package", "invalid_kit"):
        archive = str(args.directory.absolute()) + ".repacked.tar.gz"
        yield [sys.executable, CLI.parents[2] / "scripts/sdk.py", archive, *info["pack_flags"]]
        yield [CLI, "new", args.directory.absolute(), "--template", args.template, "--kit", archive]
    if code == "replay_diverged" and args.command == "diagnose":
        yield [CLI, "diagnose", args.baseline.absolute(), args.candidate.absolute(),
               "--inputs", args.output.absolute() / "inputs.json",
               *("--select=" + name for name in args.select),
               *("--tolerance=" + item for item in args.tolerance),
               *(["--pixels"] if args.pixels else []),
               "--output", str(args.output.absolute()) + ".repeat"]
    if not project:
        return
    local = ["--project", project]
    if code == "unsupported_host":
        yield [CLI, "build", *local, "--target", info["supported"], "--output", args.output.absolute()]
    elif code == "stale_artifact":
        yield [CLI, "build", *local, "--target", info["backend"], "--output",
               str(args.build.absolute()) + ".rebuilt"]
    elif code == "replay_diverged" and args.command == "replay":
        yield [CLI, "replay", args.trace.absolute(), *local, "--from-tick", str(args.from_tick)]
    elif code in ("invariant_failed", "replay_diverged") and info.get("case"):
        for operation in ("replay", "recheck"):
            yield [CLI, "audit", *local, "--backend", args.backend, "--" + operation, info["case"],
                   "--output", str(args.output.absolute()) + "." + operation]
    elif code == "scenario_failed":
        yield [CLI, "test", *local, "--scenario=" + info["scenario"]]
    elif code == "compiler_failed":
        yield [CLI, "doctor", *local]
        yield [CLI, "test" if info["operation"] == "test" else "check", *local]
    elif code in ("missing_file", "probe_failed", "process_failed"):
        if "target" in info.get("tools", {}):
            from portable_build import RUST, WASM
            yield ["rustup", "target", "add", "--toolchain", RUST, WASM]
        yield [CLI, "doctor", *local]
    elif code == "invalid_json" and info.get("path"):
        yield [sys.executable, "-I", "-m", "json.tool", info["path"]]
    elif code != "ok":
        yield [CLI, "describe", *local]


@contextmanager
def report(args):
    if not args.diagnostics:
        yield
        return
    path = args.diagnostics
    if any(isinstance(v, Path) and v.resolve() == path.resolve()
           for k, v in vars(args).items() if k != "diagnostics"):
        raise ValueError("choose a separate diagnostics file")
    result = dict(format=FORMAT, command=args.command, details={})
    if getattr(args, "project", None):
        result["project"] = str(args.project.absolute())
    with open(path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
        token = _active.set(result)
        status = 0
        try:
            yield
        except SystemExit as exc:
            status = int(exc.code) if isinstance(exc.code, int) else int(exc.code is not None)
            raise
        except KeyboardInterrupt:
            status = 130
            note("interrupted", "Command interrupted.")
            raise
        except Exception as exc:
            status = 1
            error(exc)
            raise
        finally:
            _active.reset(token)
            result.setdefault("code", "command_failed" if status else "ok")
            result.update(exit=status, recovery=list(recovery(args, result)))
            json.dump(result, stream, default=str, indent=2)
            stream.write("\n")
