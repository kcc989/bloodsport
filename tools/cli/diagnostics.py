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


@contextmanager
def silent_trial():
    """The suite owns the final verdict, including rejected reduction attempts."""
    token = _active.set(None)
    try:
        yield
    finally:
        _active.reset(token)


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


def reproduce(args, project, *, pinned=False):
    """Reconstruct only known local arguments. Never copy an app message into argv."""
    cmd = [CLI, args.command]
    if args.command == "replay":
        if args.allow_tuning:
            cmd.append("--allow-tuning")
        cmd.extend([args.trace.absolute(), "--from-tick", str(args.from_tick)])
    if project:
        cmd.extend(["--project", project])
    elif args.command == "run":
        cmd.append("--example=" + args.example)
    if not project and getattr(args, "adapter", None):
        cmd.extend(["--adapter", args.adapter.absolute()])
    if getattr(args, "isolated", False):
        cmd.append("--isolated")
    if getattr(args, "timeout_ms", None) is not None:
        cmd.extend(["--timeout-ms", str(args.timeout_ms)])
    if args.command == "run" and args.inputs:
        cmd.extend(["--inputs", args.inputs.absolute()])
    if args.command == "audit":
        if args.runtime:
            cmd.append("--runtime")
            if args.retries is not None:
                cmd.extend(["--retries", str(args.retries)])
            if args.actions:
                cmd.extend(["--actions", args.output.absolute() / "actions.json" if pinned else args.actions.absolute()])
                if pinned or args.pin:
                    cmd.extend(["--pin", args.output.absolute() / "receipt.json" if pinned else args.pin.absolute()])
                if args.profile_phases:
                    cmd.append("--profile-phases")
                if args.timing_ms is not None:
                    cmd.extend(["--timing-ms", str(args.timing_ms)])
        cmd.extend(["--backend", args.backend, "--output", str(args.output.absolute()) + ".retry"])
        for name in ("against", "replay", "recheck"):
            if path := getattr(args, name):
                cmd.extend(["--" + name, path.absolute()])
        for seed in args.seed or []:
            cmd.extend(["--seed", str(seed)])
        for name in ("steps", "budget"):
            if getattr(args, name) is not None:
                cmd.extend(["--" + name, str(getattr(args, name))])
    if args.command == "fuzz":
        cmd.extend(["--seed", str(args.seed), "--steps", str(args.steps), "--cases", str(args.cases)])
    if args.command in ("test", "play"):
        cmd.append("--scenario=" + args.scenario)
    if args.command == "play":
        cmd.extend(["--suite", args.suite.absolute()])
        if args.assertions:
            cmd.extend(["--assertions", args.assertions.absolute()])
    if args.command == "reduce":
        cmd.extend(["--bundle", args.bundle.absolute(), "--attempts", str(args.attempts),
                    "--output", str(args.output.absolute()) + ".retry"])
    return cmd


def recovery(args, result):
    code, info = result["code"], result["details"]
    project = result.get("project")
    runtime = code in ("application_crash", "application_exit", "application_timeout", "output_limit",
                       "malformed_stream", "browser_error")
    if code in ("behavioral_regression", "behavior_changed", "performance_only"):
        yield reproduce(args, project, pinned=True)
        return
    if args.command == "audit" and args.runtime and info.get("case"):
        for operation in ("replay", "recheck"):
            yield [CLI, "audit", "--runtime", "--project", project, "--backend", args.backend,
                   "--" + operation, info["case"], "--output", str(args.output.absolute()) + "." + operation]
        return
    if code in ("runtime_unstable", "runtime_timeout", "runtime_unconfirmed", "runtime_diverged"):
        yield reproduce(args, project)
        return
    if runtime and args.command in ("run", "replay", "audit", "fuzz", "test", "play", "reduce"):
        yield reproduce(args, project)
        return
    if code == "recorder_requires_minimal_kit" or (getattr(args, "recorder", False)
            and code in ("missing_package", "invalid_kit", "missing_file")):
        from recording.capabilities import inventory
        archive = str(args.directory.absolute()) + ".repacked.tar.gz"
        yield [sys.executable, CLI.parents[2] / "scripts/sdk.py", archive, *inventory()["pack_flags"]]
        yield [CLI, "new", args.directory.absolute(), "--kit", archive, "--recorder"]
        return
    if code in ("missing_package", "invalid_kit"):
        archive = str(args.directory.absolute()) + ".repacked.tar.gz"
        yield [sys.executable, CLI.parents[2] / "scripts/sdk.py", archive, *info["pack_flags"]]
        yield [CLI, "new", args.directory.absolute(), "--template", args.template, "--kit", archive]
    if (runtime or code == "replay_diverged") and args.command == "diagnose":
        yield [CLI, "diagnose", args.baseline.absolute(), args.candidate.absolute(),
               *(["--recorded"] if args.recorded else []),
               "--inputs", args.inputs.absolute() if runtime else args.output.absolute() / "inputs.json",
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
        yield reproduce(args, project)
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
