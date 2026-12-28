"""Paired, same-backend runtime audits with independently built applications."""
import json
import os
import platform
import re
import shutil
from time import perf_counter_ns

import audit
from adapters import canonical
import diagnose
import diagnostics
import parity
import runtime_case

FORMAT = "bloodsport.runtime-pair.1"
SIDES = ("reference", "candidate")


def environment(app):
    tools = ["blood", os.getenv("BLOOD_CC", "clang")]
    if app.backend == "web":
        tools.extend(["wasm-ld", os.getenv("CHROMIUM", "/usr/bin/chromium")])
    solver_tools = None
    if app.config.get("solver"):
        tools.extend(["cargo", "rustc"])
        if "kit" in app.config:
            solver_tools = json.loads((app.build / "solver-build.json").read_bytes())["tools"]
    return dict(backend=app.backend, os=platform.system(), arch=platform.machine(), solver_tools=solver_tools,
                python=platform.python_version(), driver=app.info["driver_sha256"],
                tools=[diagnose.tool(tool)[1] for tool in tools])


def receipt(app):
    files = {p.relative_to(app.build).as_posix(): diagnose.digest(p)
             for p in app.build.rglob("*") if p.is_file()}
    if files != app.info["files"]:
        raise diagnostics.failure("stale_receipt", "compiled files changed during the comparison")
    if app.config.get("solver") and "kit" in app.config:
        import rewind
        try:
            rewind.verify_receipt(app.build, app.backend, app.config)
        except ValueError as err:
            raise diagnostics.failure("stale_receipt", "solver artifacts differ from their build receipt") from err
    return dict(source=runtime_case.identity(app), build=parity.sha(files))


def read_pin(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8192:
        raise ValueError("expected a bounded reference receipt")
    envelope = json.loads(path.read_bytes())
    data = envelope["receipt"]
    fields = {"toolchain", "environment", "contract", "inputs", "reference_source", "reference_build",
              "candidate_source", "candidate_build", "reference_result"}
    if (set(envelope) != {"receipt", "sha256"} or type(data) is not dict
            or set(data) != fields | {"format"} or data["format"] != FORMAT
            or any(not re.fullmatch("[0-9a-f]{64}", data[k]) for k in fields)
            or parity.sha(data) != envelope["sha256"]):
        raise ValueError("invalid runtime receipt")
    return data


def first_change(old, new, names, selected):
    a, b = old["frames"], new["frames"]
    for i, (left, right) in enumerate(zip(a, b)):
        changed = diagnose.changed_fields(left, right, selected)
        if changed:
            return dict(tick=i, action=names[i], streams=list(changed), hashes=changed)
    if len(a) != len(b):
        index = min(len(a), len(b))
        return dict(tick=index, action=names[index], missing="candidate" if len(a) > len(b) else "reference")
    if old["reason"] != new["reason"] or old["detail"] != new["detail"]:
        return dict(tick=None, boundary="after_last_confirmed_row")


def classify(results, samples, threshold, first):
    old, new = results
    if old["reason"] != "passed":
        return "reference_failed", 2
    if new["reason"] != "passed":
        if not new["frames"]:
            return "runtime_unconfirmed", 2
        return "behavioral_regression", 1
    if first:
        return "behavior_changed", 1
    if threshold is not None and max(min(samples[1]) - max(samples[0]),
                                     min(samples[0]) - max(samples[1])) >= threshold * 1000000:
        return "performance_only", 1
    return "matched", 0


def run(args, tmp, seeds):
    if (not args.actions or len(seeds) != 1 or args.steps is not None or args.budget is not None
            or args.project.resolve() == args.against.resolve()):
        raise ValueError("use two separate projects, --actions, one optional seed and no reduction options")
    if args.actions.is_symlink() or not args.actions.is_file() or args.actions.stat().st_size > 8192:
        raise ValueError("expected a bounded file of registered action names")
    names = json.loads(args.actions.read_bytes())
    if type(names) is not list or not 1 <= len(names) <= 32 or any(type(n) is not str for n in names):
        raise ValueError("expected 1..32 registered action names")
    seed = seeds[0]
    retries = 2 if args.retries is None else args.retries
    timeout = args.timeout_ms or (20000 if args.backend == "web" else 3000)
    if (not 1 <= retries <= 3 or timeout > 20000
            or args.timing_ms is not None and (retries < 2 or not 1 <= args.timing_ms < timeout)):
        raise ValueError("use 1..3 retries, 2+ for timing, and a positive timing margin below the deadline")
    pin = read_pin(args.pin) if args.pin else None
    apps = [audit.App(folder, tmp / label, args.backend, timeout)
            for folder, label in zip((args.against, args.project), SIDES)]
    old, new = apps
    if old.key != new.key or pin and old.key != pin["contract"]:
        raise diagnostics.failure("schema_changed", "project input or public telemetry contracts differ")
    if any(name not in old.spec["inputs"] for name in names):
        raise ValueError("unknown application action")
    inputs = parity.sha([names, seed, timeout])
    host = environment(old)
    built = [receipt(app) for app in apps]
    binding = dict(format=FORMAT, toolchain=parity.sha(host), contract=old.key, inputs=inputs)
    for label, record in zip(SIDES, built):
        binding.update({label + "_" + k: v for k, v in record.items()})
    if pin:
        if pin["toolchain"] != binding["toolchain"]:
            raise diagnostics.failure("environment_mismatch", "pinned host, driver or compiler differs")
        if pin["inputs"] != inputs:
            raise diagnostics.failure("stale_receipt", "actions, seed or deadline differ from pinned run")
        if (any(pin[k] != binding[k] for k in ("reference_source", "reference_build"))
                or pin["candidate_source"] == binding["candidate_source"]
                and pin["candidate_build"] != binding["candidate_build"]):
            raise diagnostics.failure("stale_receipt", "reference drift or changed artifact for unchanged source")
    samples = [[], []]
    results = [None, None]
    renderer = None
    for repeat in range(retries + 1):
        for i in (0, 1) if repeat % 2 == 0 else (1, 0):
            app = apps[i]
            start = perf_counter_ns()
            reason, detail, public, violation = runtime_case.observe(app, seed, names)
            elapsed = perf_counter_ns() - start
            if reason == "application_timeout":
                raise diagnostics.failure("runtime_timeout", "paired trial exceeded deadline",
                                          side=SIDES[i], confirmed=len(public))
            if app.backend == "web":
                if not app.info.get("browser") or not app.info.get("renderer"):
                    raise diagnostics.failure("environment_mismatch", "browser identity unavailable")
                observed = dict(version=app.info["browser"], renderer_sha256=parity.sha(app.info["renderer"]))
                if (renderer and renderer != observed
                        or pin and pin["environment"] != parity.sha(dict(host, browser=observed))):
                    raise diagnostics.failure("environment_mismatch", "browser or renderer changed")
                renderer = observed
                elapsed = app.actions_ns
            samples[i].append(elapsed)
            trial = dict(reason=reason, detail=detail, violation_tick=violation,
                         frames=[public[k] for k in range(len(public))])
            if results[i] is not None and results[i] != trial:
                raise diagnostics.failure("runtime_unstable", "public trial results changed", side=SIDES[i])
            results[i] = trial
    if environment(new) != host:
        raise diagnostics.failure("environment_mismatch", "toolchain changed during comparison")
    host.update(browser=renderer)
    binding.update(environment=parity.sha(host), reference_result=parity.sha(results[0]))
    for app, record in zip(apps, built):
        if receipt(app) != record:
            raise diagnostics.failure("stale_receipt", "source changed during comparison")
    if pin and pin["environment"] != binding["environment"]:
        raise diagnostics.failure("environment_mismatch", "pinned environment differs")
    if pin and pin["reference_result"] != binding["reference_result"]:
        raise diagnostics.failure("stale_receipt", "reference observations differ from pinned run")
    first = first_change(*results, names, old.selected)
    status, code = classify(results, samples, args.timing_ms, first)
    report = dict(format=FORMAT, status=status, first_divergence=first, seed=seed,
                  timeout_ms=timeout, timing_ms=args.timing_ms, environment=host,
                  scope="controlled actions" if args.backend == "web" else "native process including startup",
                  samples_ns=dict(zip(SIDES, samples)), results=dict(zip(SIDES, results)), binding=binding)
    if status == "performance_only":
        report["candidate_timing"] = "slower" if min(samples[1]) > max(samples[0]) else "faster"
    out = tmp / "evidence"
    out.mkdir()
    diagnose.write(out / "report.json", report)
    diagnose.write(out / "actions.json", names)
    if code != 2:
        diagnose.write(out / "receipt.json", dict(receipt=binding, sha256=parity.sha(binding)))
    shutil.copytree(out, args.output)
    print(canonical(report))
    if code:
        diagnostics.note(status, "Review paired runtime observations and timings.",
                         report=(args.output / "report.json").absolute(), first_divergence=first)
    return code
