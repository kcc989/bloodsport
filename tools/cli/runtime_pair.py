"""Paired, same-backend runtime audits with independently built applications."""
import json
import os
import platform
from pathlib import Path
import re
import shutil
from statistics import median
from time import perf_counter_ns

import audit
from adapters import canonical
import diagnose
import diagnostics
import parity
import runtime_case

FORMAT = "bloodsport.runtime-pair.1"
SIDES = ("reference", "candidate")


def cpu_digest():
    # Bind coarse execution conditions without persisting machine IDs or raw CPU information.
    model, quota = platform.processor(), None
    if platform.system() == "Linux":
        try:
            with Path("/proc/cpuinfo").open() as stream:
                model = next((line.partition(":")[2].strip() for line in stream
                              if line.startswith("model name")), model)
        except OSError:
            pass
        try:
            quota = Path("/sys/fs/cgroup/cpu.max").read_text().strip()
        except OSError:
            pass
    count = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    return parity.sha([platform.release(), model, count, quota])


def environment(app):
    tools = ["blood", os.getenv("BLOOD_CC", "clang")]
    if app.backend == "web":
        tools.extend(["wasm-ld", os.getenv("CHROMIUM", "/usr/bin/chromium")])
    elif app.spec.get("subphases"):
        tools.append("ar")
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


def split_marks(sample, count, backend):
    """Ordered [start,end) pairs on one thread. Never add child time to parent time."""
    marks = sample.pop("marks", [])
    # The web clock can round to 100 us. Never subtract timestamps across clocks.
    slack = 100000 if backend == "web" else 0
    if (type(marks) is not list or len(marks) != count or not marks or marks[0] != 0
            or any(type(v) is not int or v < 0 for v in marks) or marks != sorted(marks)
            or marks[-1] > sample["step_roundtrip_ns"] + slack):
        raise diagnostics.failure("invalid_phase_stream", "expected ordered marker pairs inside each step",
                                  tick=sample["index"], expected=count)
    for j in range(0, count, 2):
        sample[f"span{j//2}"] = marks[j+1] - marks[j]


def phase_report(labels, names, trials, margin_ms, backend, timeout, spans=()):
    """One cell per registered boundary and action. Keep the paired order for review."""
    cells = []
    margin = margin_ms * 1000000
    count = len(trials[0])
    boundaries = [(key, label, "input_ns" if key == "input" else "step_roundtrip_ns", {})
                  for key, label in sorted(labels.items())]
    for j, span in enumerate(spans):
        boundaries.append(("subphase", span["label"], f"span{j}",
                           dict(parent=labels["step"], kind=span["kind"], order=j)))
    for key, label, field, metadata in boundaries:
        for i, name in enumerate(names):
            if any(len(pair) != count or any(len(rows) != len(names) or rows[i]["index"] != i
                                            for rows in pair) for pair in trials):
                raise ValueError("incomplete phase trial")
            a, b = [[rows[i][field] for rows in pair] for pair in trials]
            if any(type(x) is not int or not 0 <= x <= timeout * 1000000 for x in a+b):
                raise ValueError("invalid phase duration")
            deltas = [y-x for x, y in zip(a, b, strict=True)]
            if min(b) - max(a) >= margin:
                verdict = "slower"
            elif min(a) - max(b) >= margin:
                verdict = "faster"
            elif any(abs(d) >= margin for d in deltas):
                verdict = "inconclusive"
            else:
                verdict = "within_margin"
            cells.append(dict(**metadata, phase=label, boundary=key, tick=i, action=name, status=verdict,
                              reference_ns=a, candidate_ns=b, paired_median_delta_ns=median(deltas)))
    statuses = {cell["status"] for cell in cells}
    summary = ("separated" if statuses & {"slower", "faster"} else
               "inconclusive" if "inconclusive" in statuses else "within_margin")
    attributes = {}
    if spans:
        attributes.update(attribution="ordered non-overlapping siblings within inclusive step",
                          subphase_clock="performance.now" if backend == "web" else "CLOCK_MONOTONIC",
                          includes_waits=True)
    return dict(**attributes, status=summary, timer="host monotonic elapsed ns", gpu_timer=False, warmup_pairs=1,
                measured_pairs=count, margin_ms=margin_ms, samples=cells,
                scope="Playwright input and step round trip" if backend == "web"
                      else "native command dispatch and ABI step through observation")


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
    if args.profile_phases and args.timing_ms is None:
        raise ValueError("--profile-phases requires --timing-ms")
    pin = read_pin(args.pin) if args.pin else None
    apps = [audit.App(folder, tmp / label, args.backend, timeout)
            for folder, label in zip((args.against, args.project), SIDES)]
    old, new = apps
    if old.key != new.key or pin and old.key != pin["contract"]:
        raise diagnostics.failure("schema_changed", "project input or public telemetry contracts differ")
    if any(name not in old.spec["inputs"] for name in names):
        raise ValueError("unknown application action")
    controls = [names, seed, timeout]
    if args.profile_phases:
        if not old.spec.get("phases"):
            raise ValueError("register audit.phases on both controlled applications")
        controls.extend(["phase-profile.1", args.timing_ms, retries])
    inputs = parity.sha(controls)
    host = environment(old)
    if args.profile_phases:
        host.update(cpu_sha256=cpu_digest())
    built = [receipt(app) for app in apps]
    binding = dict(format=FORMAT, toolchain=parity.sha(host), contract=old.key, inputs=inputs)
    for label, record in zip(SIDES, built):
        binding.update({label + "_" + k: v for k, v in record.items()})
    if pin:
        if pin["toolchain"] != binding["toolchain"]:
            raise diagnostics.failure("environment_mismatch", "pinned host, driver or compiler differs")
        if pin["inputs"] != inputs:
            raise diagnostics.failure("stale_receipt", "actions, seed, phase settings or deadline differ from pinned run")
        if (any(pin[k] != binding[k] for k in ("reference_source", "reference_build"))
                or pin["candidate_source"] == binding["candidate_source"]
                and pin["candidate_build"] != binding["candidate_build"]):
            raise diagnostics.failure("stale_receipt", "reference drift or changed artifact for unchanged source")
    samples = [[], []]
    results = [None, None]
    renderer = None
    trials = [[], []]
    spans = old.spec.get("subphases", [])
    for repeat in range(-1 if args.profile_phases else 0, retries + 1):
        for i in (0, 1) if repeat % 2 == 0 else (1, 0):
            app = apps[i]
            if args.profile_phases:
                app.profile = dict(case=repeat, limit=len(names), samples=[], markers=2*len(spans))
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
            if args.profile_phases and spans and reason in ("passed", "invariant_failed"):
                for sample in app.profile["samples"]:
                    split_marks(sample, 2*len(spans), app.backend)
            if repeat >= 0:
                samples[i].append(elapsed)
                if args.profile_phases:
                    trials[i].append(app.profile["samples"])
            trial = dict(reason=reason, detail=detail, violation_tick=violation,
                         frames=[public[k] for k in range(len(public))])
            if results[i] is not None and results[i] != trial:
                raise diagnostics.failure("runtime_unstable", "public trial results changed", side=SIDES[i])
            results[i] = trial
    final_host = environment(new)
    if args.profile_phases:
        final_host.update(cpu_sha256=cpu_digest())
    if final_host != host:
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
    status, code = classify(results, samples, None if args.profile_phases else args.timing_ms, first)
    report = dict(format=FORMAT, status=status, first_divergence=first, seed=seed,
                  timeout_ms=timeout, timing_ms=args.timing_ms, environment=host,
                  scope="controlled actions" if args.backend == "web" else "native process including startup",
                  samples_ns=dict(zip(SIDES, samples)), results=dict(zip(SIDES, results)), binding=binding)
    if args.profile_phases and status == "matched":
        profile = phase_report(old.spec["phases"], names, trials, args.timing_ms, args.backend, timeout, spans)
        report["profile"] = profile
        directions = {cell["status"] for cell in profile["samples"]} & {"faster", "slower"}
        if directions:
            status, code = "performance_only", 1
            report.update(status=status, candidate_timing=next(iter(directions)) if len(directions) == 1 else "mixed")
    elif status == "performance_only":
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
