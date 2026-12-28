#!/usr/bin/env python3
"""Build, run, inspect and capture Bloodsport applications. Requires Python 3.10+ and Blood 0.0.25."""
# Start this through ./bloodsport, which runs the commands that moved to Blood (see app/) itself.
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
import adapters
import diagnose
import diagnostics
import frames
import lifecycle
import projects
import parity
import recordings
import scenarios
import seek

ROOT = Path(__file__).resolve().parents[2]
# Each registration specifies its optional dependencies, command range and demo.
APPS = {
    "custom-world": (["clock"], 2, [1, 1, 2, 0, 1]),
    "platformer": (["action", "world"], 1, [1] + [0] * 6 + [1, 0, 0, 0]),
}
FORMAT = recordings.LEGACY


def stage(directory, apps):
    """Isolate examples from unrelated workspace members and build outputs."""
    paths = {"extras/replay", "tools/inspector"}
    for app in apps:
        if app == "dispatch":
            paths.add("tools/cli/dispatch")
            continue
        paths.add(f"examples/{app}")
        paths.update(f"extras/{dep}" for dep in APPS[app][0])
    for path in paths:
        target = directory / path
        target.mkdir(parents=True)
        for source in (ROOT / path).glob("*.blood"):
            shutil.copyfile(source, target / source.name)
    (directory / "workspace.blood").write_text(
        "Workspace { members: " + json.dumps(sorted(paths)) + " }\n"
    )


def blood(directory, *args):
    subprocess.run(["blood", *args], cwd=directory, stdout=sys.stderr, check=True)


def execute(directory, app, commands, timeout_ms):
    if (type(commands) is not list or not 1 <= len(commands) <= 100_000
            or any(type(c) is not int or not 0 <= c <= APPS[app][1] for c in commands)):
        raise ValueError(f"expected 1..100000 commands in 0..{APPS[app][1]}")
    entry = "bs_" + app.replace("-", "_") + ".main"
    blood(directory, "build", entry, "-o", "demo")
    payload = json.dumps(commands).encode()
    start = time.perf_counter_ns()
    with lifecycle.trial([directory / "demo"], payload, directory, lifecycle.Progress(timeout_ms)) as lines:
        output = b"".join(lines)
    elapsed = time.perf_counter_ns() - start
    rows = output.splitlines()
    if len(rows) != 2 * len(commands):
        raise ValueError("incomplete trace")
    ticks = []
    for i in range(len(commands)):
        checkpoint, sample = map(json.loads, rows[2*i:2*i+2])
        if checkpoint["tick"] != i or sample["tick"] != i:
            raise ValueError(f"unexpected tick at {i}")
        ticks.append(dict(checkpoint, sample=sample))
    print(f"{app}: {len(ticks)} ticks, {elapsed / 1e6:.3f} ms native process including trace IO",
          file=sys.stderr)
    return dict(format=FORMAT, example=app, inputs=commands, ticks=ticks)


def launch(directory, app, commands, adapter, start=0, prior=None, observe=None, cwd=None, schema=None, timeout_ms=lifecycle.DEFAULT_MS):
    if app in APPS or app == "dispatch":
        if adapter:
            raise ValueError("choose a distinct name for an external adapter")
        stage(directory, [app])
        if app in APPS:
            if observe:
                raise ValueError("live inspection requires a v2 adapter")
            return execute(directory, app, commands, timeout_ms)
        blood(directory, "build", "bs_dispatch.main", "-o", "dispatch")
        adapter = directory / "dispatch"
    elif not adapter:
        raise ValueError("external example requires an explicit --adapter executable")
    return adapters.execute_adapter(adapter, app, commands, start, prior, observe, cwd, schema, timeout_ms=timeout_ms)


def main():
    parser = argparse.ArgumentParser(prog="bloodsport", description=__doc__)
    parser.add_argument("--diagnostics", type=Path, metavar="NEW.json", help="save command outcome and recovery argv")
    subs = parser.add_subparsers(dest="command", required=True)
    new = subs.add_parser("new", help="create an independent Blood workspace")
    new.add_argument("directory", type=Path)
    new.add_argument("--kit", type=Path, help="install and audit selected dependencies from a trusted kit")
    new.add_argument("--recorder", action="store_true", help="add focused controls to a minimal --kit project")
    new.add_argument("--template", choices=projects.TEMPLATES, default="minimal")
    api = subs.add_parser("api", help="query Blood packages and public symbols")
    api.add_argument("--guide", action="store_true", required=True, help="show package capabilities, checks and documented hosts")
    api.add_argument("--workspace", type=Path, default=ROOT)
    api.add_argument("--package")
    api.add_argument("--symbol")
    api.add_argument("--search", help="case-insensitive public symbol, signature or documentation text")
    api.add_argument("--examples", action="store_true", help="list workspace examples and direct dependencies")
    api.add_argument("--limit", type=int, default=25, help="maximum search results, 1..200")
    schema = subs.add_parser("schema", help="list or emit JSON Schemas")
    schema.add_argument("--project", type=Path)
    schema.add_argument("name", nargs="?")
    kit = subs.add_parser("export-repro", help="verify and export a sanitized standalone native case")
    kit.add_argument("--bundle", type=Path, required=True)
    kit.add_argument("--template", choices=["graphics", "physics"], required=True)
    kit.add_argument("--output", type=Path, required=True)
    live = subs.add_parser("live", help="inspect a local browser app over standard input")
    live.add_argument("--project", type=Path, required=True)
    live.add_argument("--allow-tuning", action="store_true")
    live.add_argument("--allow-reload", action="store_true")
    repro = subs.add_parser("reproduce", help="replay a reduced browser assertion on Linux")
    repro.add_argument("--project", type=Path, required=True)
    repro.add_argument("--bundle", type=Path, required=True)
    repro.add_argument("--output", type=Path, required=True)
    repro.add_argument("--atol", type=float, default=0)
    repro.add_argument("--raster-mode", choices=("exact", "bounded"), default="exact",
                       help="strict bytes or capped one-level RGB variation with identical draw data")
    repro.add_argument("--pixels", type=Path, help="new directory for strict failure readback")
    repro.add_argument("--adapter", type=Path, help="explicit trusted native driver")
    explore = subs.add_parser("explore", help="exercise a controlled browser host twice per case")
    explore.add_argument("--project", type=Path, required=True)
    choices = explore.add_mutually_exclusive_group(required=True)
    choices.add_argument("--seed", type=int)
    choices.add_argument("--inputs", type=Path)
    explore.add_argument("--cases", type=int, default=2)
    explore.add_argument("--steps", type=int, default=16)
    explore.add_argument("--shrink", type=int, default=4)
    explore.add_argument("--profile-frames", type=int, default=0, help="time the first 1..128 input frames")
    explore.add_argument("--capture-failure", action="store_true", help="read back the reduced assertion frame")
    explore.add_argument("--on-failure", type=Path)
    session = subs.add_parser("session", help="resume each line with application-registered content")
    session.add_argument("--project", type=Path, required=True)
    session.add_argument("--content", type=Path, required=True)
    session.add_argument("--record", type=Path)
    audit = subs.add_parser("audit", help="compare registered telemetry invariants over a bounded seed suite")
    audit.add_argument("--project", type=Path, required=True)
    audit.add_argument("--backend", choices=["native", "web"], default="native")
    audit.add_argument("--output", type=Path, required=True)
    audit.add_argument("--runtime", action="store_true", help="reduce a repeatable supervised failure on one seed")
    audit.add_argument("--actions", type=Path, help="runtime pair: 1..32 registered input names")
    audit.add_argument("--pin", type=Path, help="runtime pair: check a prior reference receipt")
    audit.add_argument("--timing-ms", type=int, help="runtime pair: minimum separation of all samples")
    audit.add_argument("--profile-phases", action="store_true",
                       help="apply --timing-ms to registered per-action phases after one warmup pair")
    audit.add_argument("--retries", type=int, help="additional runtime confirmations per proof, 1..3")
    audit.add_argument("--seed", type=int, action="append")
    audit.add_argument("--steps", type=int)
    audit.add_argument("--budget", type=int, help="maximum reduction attempts per failing seed")
    mode = audit.add_mutually_exclusive_group()
    mode.add_argument("--against", type=Path, help="trusted reference project with matching telemetry contract")
    mode.add_argument("--replay", type=Path, help="require the same recorded public failure")
    mode.add_argument("--recheck", type=Path, help="test a recorded failure on a revised project")
    search = subs.add_parser("seek", help="try registered legal actions toward a public objective")
    search.add_argument("--project", type=Path, required=True)
    search.add_argument("--objective", required=True)
    search.add_argument("--policy", choices=seek.POLICIES, action="append")
    search.add_argument("--seed", type=int, action="append")
    search.add_argument("--steps", type=int, default=8)
    search.add_argument("--budget", type=int, default=64)
    search.add_argument("--checkpoint", action="store_true", help="restore each parent path from its local save")
    search.add_argument("--build", type=Path, help="trusted native launch build for a physics project")
    search.add_argument("--capture", action="store_true")
    search.add_argument("--output", type=Path, required=True)
    search.add_argument("--isolated", action="store_true")
    source = search.add_mutually_exclusive_group()
    source.add_argument("--interactive", action="store_true", help="one JSON action per line on stdin")
    source.add_argument("--actions", type=Path, help="JSON array of named actions")
    source.add_argument("--replay", type=Path, help="verify a previously exported run folder")
    fuzz = subs.add_parser("fuzz", help="exercise registered input corpus and progress contract")
    fuzz.add_argument("--project", type=Path, required=True)
    fuzz.add_argument("--seed", type=int, required=True)
    fuzz.add_argument("--cases", type=int, default=8)
    fuzz.add_argument("--steps", type=int, default=32)
    fuzz.add_argument("--timeout-ms", type=int, default=2000)
    fuzz.add_argument("--on-failure", type=Path)
    doctor = subs.add_parser("doctor", help="probe selected project build dependencies")
    doctor.add_argument("--project", type=Path, required=True)
    build = subs.add_parser("build", help="export a program, web site or Linux host library")
    build.add_argument("--project", type=Path, required=True)
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--target", choices=["native", "web"])
    describe = subs.add_parser("describe", help="list registrations as JSON")
    bench = subs.add_parser("bench", help="measure repeated deterministic native runs")
    bench.add_argument("--project", type=Path, required=True)
    bench.add_argument("--repeat", type=int, default=5)
    bench.add_argument("--inputs", type=Path)
    bench.add_argument("--scenario")
    for cmd in ("check", "test"):
        action = subs.add_parser(cmd, help=f"{cmd} built-ins or an independent project")
        action.add_argument("--project", type=Path)
        action.add_argument("--isolated", action="store_true", help="stage declared project sources")
        if cmd == "test":
            action.add_argument("--scenario")
            action.add_argument("--record", type=Path, help="save a scenario trace before checking assertions")
            action.add_argument("--evidence", type=Path, help="new project scenario timeline and optional frames")
            action.add_argument("--on-failure", type=Path, help="new folder for failed scenario assertions")
    run = subs.add_parser("run", help="execute a registered application")
    run.add_argument("--port", type=int, default=0, help="web loopback port (default ephemeral)")
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--example")
    source.add_argument("--project", type=Path)
    run.add_argument("--inputs", type=Path, help="JSON array of per-tick commands")
    run.add_argument("--record", type=Path, help="create a new headless trace")
    run.add_argument("--live", metavar="STREAM", help="emit selected observations immediately as JSON lines")
    replay = subs.add_parser("replay")
    replay.add_argument("trace", type=Path)
    replay.add_argument("--allow-tuning", action="store_true", help="replay recorded preset actions")
    for command in (describe, replay):
        command.add_argument("--project", type=Path)
    replay.add_argument("--from-tick", type=int, default=0, help="first tick to execute")
    for command in (run, replay, audit):
        command.add_argument("--timeout-ms", type=int, help="per application trial, 100..120000 ms excluding build")
    for command in (run, replay):
        command.add_argument("--adapter", type=Path, help="trusted external v2 program")
    for command in (run, replay, build, bench, fuzz, explore, repro):
        command.add_argument("--isolated", action="store_true", help="stage declared project sources")
    inspect = subs.add_parser("inspect")
    inspect.add_argument("trace", type=Path)
    mode = inspect.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stream")
    mode.add_argument("--object", help="project one registered public object at each selected tick")
    inspect.add_argument("--diff", action="store_true", help="compare --object at the two --ticks endpoints")
    inspect.add_argument("--component", help="restrict object diff to this registered component")
    inspect.add_argument("--generation", type=int, help="require the same live generation at both endpoints")
    mode.add_argument("--schema", action="store_true")
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--timeline", action="store_true", help="one compact record per action")
    mode.add_argument("--breakpoint", help="first matching JSON assertion without tick, including snapshot")
    mode.add_argument("--snapshot", type=int, help="show post-tick snapshot")
    inspect.add_argument("--select", action="append", metavar="STREAM",
                         help="only show this registered stream in timeline or breakpoint output (repeatable)")
    inspect.add_argument("--against",type=Path,help="compare a second recorder directory without running apps")
    inspect.add_argument("--against-receipt",help="trusted SHA-256 of the second timeline receipt")
    inspect.add_argument("--compare-frames",action="store_true",help="compare recorded RGB digests too")
    inspect.add_argument("--receipt",help="trusted SHA-256 of timeline.json for a recorder directory")
    inspect.add_argument("--ticks", default="0:99999", help="inclusive start:end")

    capture = subs.add_parser("capture")
    capture.add_argument("--backend", help="backend identifier for a registered renderer")
    capture.add_argument("--output", type=Path, required=True)
    capture.add_argument("--inputs", type=Path, help="JSON frame inputs or prior manifest.json")
    capture.add_argument("--renderer", type=Path, help="trusted RGBA8 sequence adapter executable")
    capture.add_argument("--min-unique", type=int, default=1, help="require distinct decoded frames")
    compare = subs.add_parser("compare")
    compare.add_argument("--sweeps", nargs=2, type=Path, metavar=("OLD_SUITE", "NEW_SUITE"),
                         help="verify two saved sweep directories against their registrations")
    compare.add_argument("--channel-tolerance", type=int, default=0)
    compare.add_argument("--edge-tolerance", type=int, default=0, help="bounded RGB edge allowance, 1..8")
    compare.add_argument("--mask", type=Path, help="binary grayscale PNG, white includes")
    compare.add_argument("--output", type=Path, help="new directory for diagnostics")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)

    sample = subs.add_parser("sample", help="record an application backend's ordered observations")
    sample.add_argument("--adapter", type=Path, required=True)
    sample.add_argument("--backend", required=True)
    sample.add_argument("--inputs", type=Path, required=True)
    sample.add_argument("--output", type=Path, required=True)
    rewind = subs.add_parser("rewind", help="persist and verify a trusted local physics save")
    rewind.add_argument("--project", type=Path, required=True)
    rewind.add_argument("--build", type=Path, required=True, help="trusted build output folder")
    rewind.add_argument("--backend", choices=["native", "web"], required=True)
    rewind.add_argument("--output", type=Path, required=True)
    mode = rewind.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", type=Path)
    mode.add_argument("--resume", type=Path, help="trusted local save directory")
    rewind.add_argument("--at", type=int, help="zero-based first input to replay")
    rewind.add_argument("--branch", type=Path, help="replacement suffix after exact verification")
    diagnosis = subs.add_parser("diagnose", help="build two trusted projects and compare selected observations")
    diagnosis.add_argument("--recorded", action="store_true",
                           help="compare two public observation records without building or running code")
    diagnosis.add_argument("baseline", type=Path)
    diagnosis.add_argument("candidate", type=Path)
    diagnosis.add_argument("--select", required=True, action="append", metavar="STREAM",
                           help="registered stream to compare (repeatable)")
    diagnosis.add_argument("--tolerance", action="append", default=[], metavar="STREAM=ABS",
                           help="absolute allowance for a registered host coordinate, at most 0.01")
    diagnosis.add_argument("--pixels", action="store_true", help="render and compare both host checkpoint frames")
    diagnosis.add_argument("--inputs", type=Path, required=True, help="shared JSON array")
    diagnosis.add_argument("--output", type=Path, required=True, help="new report and checkpoint directory")
    diff = subs.add_parser("diff", help="compare sampled inputs and state at every tick")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("candidate", type=Path)
    diff.add_argument("--atol", type=float, default=0.0)
    contacts = subs.add_parser("manifolds", help="compare grouped solver points from matching play inputs")
    contacts.add_argument("baseline", type=Path)
    contacts.add_argument("candidate", type=Path)
    contacts.add_argument("--graph", required=True, help="graph digest key in trace provenance")
    contacts.add_argument("--output", type=Path, required=True, help="new comparison timeline directory")
    contacts.add_argument("--pose-atol", type=float, help="also compare seven pose components")
    contacts.add_argument("--atol", type=float, default=0.0, help="absolute per-field tolerance")
    summary = subs.add_parser("summarize", help="group benchmark and sampling reports by configuration")
    summary.add_argument("reports", type=Path, nargs="+")
    export = subs.add_parser("export-session", help="export verified session metadata with optional reviewed data")
    export.add_argument("--session", type=Path, required=True)
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--inputs-from", type=Path, help="include named actions validated against this suite")
    export.add_argument("--include-frames", action="store_true", help="include rebuilt application PNGs")
    record_cmd = subs.add_parser("record", help="drive a trusted interactive player over local JSON lines")
    record_cmd.add_argument("--adapter", type=Path, required=True)
    record_cmd.add_argument("--suite", type=Path, required=True)
    record_cmd.add_argument("--output", type=Path, required=True)
    record_cmd.add_argument("--breakpoint", help="end after the first matching JSON assertion without tick")
    record_cmd.add_argument("--fps", type=int, choices=(30, 60), help="pace the suite's registered sequence")
    record_cmd.add_argument("--frames", type=int, help="request 1..64 application frames with --fps")
    record_cmd.add_argument("--require-cadence", action="store_true",
                            help="fail if any requested slot is late, missing or repeats pixels")
    record_cmd.add_argument("--pipeline", type=int, choices=(2,3,4), help="bounded in-flight player requests")
    record_cmd.add_argument("--offline", action="store_true", help="run a fixed sequence without pacing")
    record_cmd.add_argument("--inputs", type=Path, help="JSON array of registered action names")
    record_cmd.add_argument("--allow-tuning", action="store_true", help="allow registered interactive presets")
    record_cmd.add_argument("--sweep", type=Path, help="compare a bounded preset plan or recheck its receipt")
    record_cmd.add_argument("--private-traces", action="store_true", help="retain full local sweep replay traces")
    record_cmd.add_argument("--name", default="session")
    reduce = subs.add_parser("reduce", help="reduce a native assertion or paired public sweep divergence")
    source = reduce.add_mutually_exclusive_group(required=True)
    source.add_argument("--bundle", type=Path)
    source.add_argument("--sweeps", nargs=2, type=Path, metavar=("OLD", "NEW"), help="paired sweep folders")
    reduce.add_argument("--roots", nargs=2, type=Path, metavar=("OLD_BUILD", "NEW_BUILD"))
    reduce.add_argument("--suite", type=Path)
    selection = reduce.add_mutually_exclusive_group()
    selection.add_argument("--seed", type=int)
    selection.add_argument("--batch-limit", type=int, help="diagnose up to 1..4 seed pairs for one visual preset")
    reduce.add_argument("--group-budget", type=int, help="share 0..40 additional trial pairs across batch groups")
    reduce.add_argument("--preset")
    reduce.add_argument("--allow-tuning", action="store_true")
    reduce.add_argument("--visual-only", action="store_true", help="diagnose matching public trials, add --attempts to minimize")
    reduce.add_argument("--mask", type=Path, help="visual-only binary PNG, white includes")
    reduce.add_argument("--channel-tolerance", type=int, default=0, help="visual-only channel tolerance (0..8)")
    reduce.add_argument("--pixels", action="store_true", help="retain selected reduced sweep frames and diffs")
    reduce.add_argument("--edge-tolerance", type=int, default=0, help="diagnose shared edges only (0..8)")
    reduce.add_argument("--verify", type=Path, help="repeat and verify a saved paired reduction")
    reduce.add_argument("--adapter", type=Path, required=True, help="trusted matching local executable")
    reduce.add_argument("--output", type=Path, required=True)
    reduce.add_argument("--attempts", type=int, help="deletion budget (0..8 for sweeps)")
    reduce.add_argument("--timeout-ms", type=int)
    draft = subs.add_parser("scenario", help="draft exact play assertions from selected trace streams")
    draft.add_argument("trace", type=Path)
    draft.add_argument("--name", required=True)
    draft.add_argument("--stream", action="append", required=True, help="registered stream, repeatable")
    draft.add_argument("--through", type=int, help="last input to keep, inclusive from zero")
    draft.add_argument("--output", type=Path, required=True, help="new JSON suite to review")
    play = subs.add_parser("play", help="drive a trusted adapter and check registered observations")
    play.add_argument("--adapter", type=Path, required=True)
    play.add_argument("--suite", type=Path, required=True)
    play.add_argument("--scenario", required=True)
    play.add_argument("--evidence", type=Path, help="new timeline, trace and adapter screenshots")
    play.add_argument("--assertions", type=Path, help="app-authored JSON list of additional checks")
    play.add_argument("--record", type=Path)
    play.add_argument("--on-failure", type=Path, help="new folder for a failed assertion bundle")
    args = parser.parse_args()
    with diagnostics.report(args):
        return dispatch(args, parser)


def dispatch(args, parser):
    if (args.command in ("run", "replay", "audit") and args.timeout_ms is not None
            and not 100 <= args.timeout_ms <= 120000):
        raise ValueError("expected --timeout-ms in 100..120000")
    if args.command == "test" and (args.record or args.on_failure or args.evidence) and not args.scenario:
        parser.error("scenario recording requires --scenario")
    if args.command == "export-repro":
        import repro_kit
        return repro_kit.export(args)
    if args.command in ("api", "schema"):
        import discovery
        print(json.dumps(discovery.guide(args) if args.command == "api" else discovery.schema(args)))
        return
    if args.command == "export-session":
        import session_export
        return session_export.export(args)
    if args.command == "record":
        if args.sweep:
            import sweep
            return sweep.run(args)
        if args.private_traces:
            raise ValueError("--private-traces requires --sweep")
        import record
        sys.exit(record.run(args, (*APPS, "dispatch")))
    if args.command == "reduce":
        if args.group_budget is not None and args.batch_limit is None:
            raise ValueError("--group-budget requires --batch-limit")
        if args.sweeps:
            if args.batch_limit is not None:
                import sweep_batch
                return sweep_batch.run(args)
            import sweep_reduce
            return sweep_reduce.run(args)
        if any(x is not None for x in (args.roots, args.suite, args.seed, args.preset, args.verify, args.batch_limit)) or (
                args.allow_tuning or args.pixels or args.edge_tolerance or args.visual_only or args.mask
                or args.channel_tolerance):
            raise ValueError("paired options require --sweeps")
        args.attempts = 24 if args.attempts is None else args.attempts
        args.timeout_ms = 2000 if args.timeout_ms is None else args.timeout_ms
        import reduce_case
        try:
            return reduce_case.command(args)
        except subprocess.TimeoutExpired:
            raise ValueError("reduction trial timed out without proof") from None
    if args.command == "scenario":
        return scenarios.draft(args, (*APPS, "dispatch"))
    if args.command == "play":
        return scenarios.play(args, (*APPS, "dispatch"))
    if args.command == "manifolds":
        import manifolds
        sys.exit(manifolds.compare(args))
    if args.command == "summarize":
        return parity.aggregate(args.reports)
    if args.command == "sample":
        return parity.sample(args.adapter, args.backend, args.inputs, args.output)
    if args.command == "rewind":
        import rewind
        return rewind.run(args)
    if args.command == "diagnose":
        sys.exit(diagnose.run(args, (*APPS, "dispatch")))
    if args.command == "diff":
        sys.exit(parity.compare(args.baseline, args.candidate, args.atol))
    if getattr(args, "scenario", None) is not None and (not args.scenario or not args.project):
        parser.error("a named scenario requires --project")
    if args.command == "inspect" and (args.receipt is not None or args.trace.is_dir()
                                      or args.against or args.against_receipt is not None or args.compare_frames):
        from recording import timelines
        if (not args.receipt or not args.timeline or not args.select or args.diff
                or args.generation is not None or args.component is not None):
            raise ValueError("use inspect DIR --timeline --receipt SHA --select FIELD --ticks START:END")
        lo, hi = map(int,args.ticks.split(":"))
        if args.against or args.against_receipt is not None or args.compare_frames:
            if not args.against or not args.against_receipt:
                raise ValueError("supply --against DIR and --against-receipt SHA")
            a = timelines.select(args.trace,args.receipt,args.select,frames=args.compare_frames)
            b = timelines.select(args.against,args.against_receipt,args.select,frames=args.compare_frames)
            print(adapters.canonical(timelines.compare(a,b,args.select,lo,hi-lo+1,args.compare_frames)))
            return
        data = timelines.load(args.trace,args.receipt,args.select)
        if hi >= data["total"]:
            raise ValueError("window exceeds observed steps")
        print(adapters.canonical(timelines.window(data,lo,hi-lo+1)))
        return
    if args.command == "new":
        if args.recorder and (not args.kit or args.template != "minimal"):
            raise diagnostics.failure("recorder_requires_minimal_kit",
                                      "Use new APP --kit KIT --recorder with the minimal template.")
        if args.kit:
            import kit
            return kit.create(args.directory, args.template, args.kit, args.recorder)
        return projects.create(args.directory, args.template)
    if args.command == "describe" and not args.project:
        from recording.capabilities import inventory
        registrations = {}
        pipelined = []
        for path in Path(__file__).with_name("players").glob("*.json"):
            suite = json.loads(path.read_bytes())
            pipelined.extend(suite.get("record_pipeline", []))
            if "record_actions" in suite:
                for name in suite.get("record_players", [path.stem]):
                    if name in registrations:
                        raise ValueError("duplicate recording player")
                    registrations[name] = path.name
        print(json.dumps(dict(discovery=["api", "schema"], api_filters=["guide", "search", "examples", "package", "symbol"],
                              browser_protocol="bloodsport.browser.1",
                              inspector_protocol="bloodsport.inspector.1",
                              pixel_protocol="bloodsport.failure-pixels.1",
                              repro_protocol="bloodsport.repro-kit.1", profile_limit=128, templates=projects.TEMPLATES, examples=[*APPS, "dispatch"],
                              kit_templates=projects.TEMPLATES, recorder=inventory(), diagnostics=diagnostics.FORMAT,
                              trial_limits=dict(timeout_ms=[100, 120000], default_adapter_ms=lifecycle.DEFAULT_MS,
                                                stdout_bytes=lifecycle.OUTPUT, stderr_bytes=lifecycle.ERROR,
                                                line_bytes=lifecycle.LINE),
                              project_file=projects.CONFIG, replay_protocol=adapters.FORMAT,
                              play_profile="bloodsport.play-profile.1",
                              record_protocol="bloodsport.record.1", sweep_protocol="bloodsport.sweep.1",
                              sweep_compare="bloodsport.sweep-compare.1",
                              sweep_reduction="bloodsport.sweep-reduction.1", sweep_visual="bloodsport.sweep-visual.1",
                              sweep_visual_reduction="bloodsport.sweep-visual-reduction.1",
                              sweep_visual_batch="bloodsport.sweep-visual-batch.1",
                              public_objects=dict(limit=16, fields=16, presets=32,
                                  components=16, diff=True), sequence_protocol="bloodsport.sequence.1",
                              pipeline_players=sorted(pipelined), session_export="bloodsport.session-export.1",
                              record_players=sorted(registrations), record_suites=registrations,
                              players=sorted(path.name for path in
                                             Path(__file__).with_name("players").iterdir()
                                             if path.is_file() and not path.suffix),
                              audit=dict(protocol="bloodsport.audit.1", runtime="bloodsport.runtime-case.1",
                                         comparison="bloodsport.runtime-pair.1", profile_phases=["input", "step"],
                                         max_subphases=8, subphase_kinds=["work", "wait"],
                                         max_retries=3, max_seeds=8, max_steps=32,
                                         max_attempts=64, backends=["native", "web"]),
                              seek=dict(protocol=seek.FORMAT, policies=seek.POLICIES, max_steps=32,
                                        max_transitions=512, max_trials_per_run=128, checkpoint=True, native=["launch.v1"]),
                              rewind=dict(protocol="bloodsport.rewind.1", backends=["native", "web"],
                                          abi="launch.v1", max_inputs=128, max_bytes=1048576),
                              diagnose=dict(format=diagnose.FORMAT, project_protocol=adapters.FORMAT,
                                            backend="native-stdio", max_inputs=diagnose.LIMIT,
                                            comparison="exact per selected stream", recorded=diagnose.RECORDED,
                                            hosts=dict(protocol="bloodsport.host-diagnosis.1", max_inputs=128,
                                                       pairs=["pointer.v1", "launch.v1"], coordinate_atol_max=.01)),
                              sample_protocol=parity.FORMAT, samplers=sorted(
                                  path.name for path in Path(__file__).with_name("samplers").iterdir()
                                  if path.is_file() and not path.suffix),
                              capture_protocol=frames.FORMAT, renderers=sorted(
                                  path.name for path in Path(__file__).with_name("renderers").iterdir()
                                  if path.is_file() and not path.suffix))))
        return
    if args.command == "capture":
        frames.capture(args.output, args.inputs, args.renderer, args.min_unique, args.backend)
        return
    if args.command == "compare":
        if args.sweeps:
            import sweep_compare
            sys.exit(sweep_compare.run(args))
        sys.exit(frames.compare(args.baseline, args.candidate, args.channel_tolerance,
                                args.edge_tolerance, args.mask, args.output))
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        config = None
        cwd = getattr(args, "project", None)
        if getattr(args, "isolated", False):
            if not cwd:
                raise ValueError("isolated execution requires --project")
            args.project = cwd = projects.isolate(cwd, directory)
        if cwd:
            prepared = projects.prepare(args, directory)
            if prepared is None:
                return
            config, args.adapter = prepared
            if config["name"] in (*APPS, "dispatch"):
                raise ValueError("project name collides with a built-in")

        schema = config.get("trace_schema") if config else None
        if args.command in ("check", "test"):
            stage(directory, [*APPS, "dispatch"])
            blood(directory, args.command)
            return
        if args.command == "run":
            app = config["name"] if config else args.example
            if args.inputs:
                try:
                    commands = json.loads(args.inputs.read_text())
                except json.JSONDecodeError as err:
                    diagnostics.note("invalid_json", err.msg, line=err.lineno, column=err.colno,
                                     path=args.inputs.absolute())
                    raise
            elif config:
                commands = config["inputs"]
            elif app in APPS:
                commands = APPS[app][2]
            elif app == "dispatch":
                commands = adapters.DEMO
            else:
                raise ValueError("external example requires --inputs")
            if config:
                scenarios.validate_count(config, commands)

            def observe(row):
                if args.live == row["stream"]:
                    print(json.dumps(row), flush=True)

            result = launch(directory, app, commands, args.adapter,
                            observe=observe if args.live else None, cwd=cwd, schema=schema,
                            timeout_ms=args.timeout_ms or lifecycle.DEFAULT_MS)
            if args.live and not any(row["stream"] == args.live for tick in result["ticks"]
                                     for row in tick["streams"]):
                raise ValueError("no observations in requested live stream")
            if config and "indexed_frame" in config:
                result["indexed_frame"] = config["indexed_frame"]
            if args.record:
                with args.record.open("x") as file:
                    json.dump(result, file)
            if not args.live:
                last = result["ticks"][-1]
                if config and "indexed_frame" in config:
                    stream = config["indexed_frame"]["stream"]
                    last = dict(last, streams=[s for s in last["streams"] if s["stream"] != stream],
                                captured_stream=stream)
                print(json.dumps(last))
            return
        trace = json.loads(args.trace.read_text())
        app = trace["example"]
        if config and (app != config["name"] or trace["format"] != config["protocol"]):
            raise ValueError("trace does not match project registration")
        legacy = trace["format"] == FORMAT
        if ((legacy and app not in APPS) or
                (not legacy and (trace["format"] != adapters.FORMAT or app in APPS))):
            raise ValueError("unsupported format or example")
        ticks = recordings.ticks(trace)
        if args.command == "inspect":
            if ((args.diff and not args.object)
                    or (args.component is not None or args.generation is not None) and not args.diff):
                raise ValueError("use --object NAME --diff --ticks A:B")
            if args.select and not args.diff:
                if not args.timeline and args.breakpoint is None:
                    raise ValueError("--select requires --timeline or --breakpoint")
                registered = trace.get("trace_schema", {}).get("streams", {})
                for name in args.select:
                    if name not in registered:
                        raise ValueError(f"unknown registered stream: {name}")
            if args.schema:
                if not trace.get("trace_schema"):
                    raise ValueError("no registered trace schema")
                print(json.dumps(trace["trace_schema"]))
                return
            if args.snapshot is not None:
                if legacy or not 0 <= args.snapshot < len(ticks):
                    raise ValueError("no snapshot at requested tick")
                print(json.dumps(ticks[args.snapshot]["snapshot"]))
                return
            lo, hi = map(int, args.ticks.split(":"))
            if args.object is not None:
                import public_objects
                if legacy or not 0 <= lo <= hi or lo >= len(ticks) or min(hi+1, len(ticks))-lo > 64:
                    raise ValueError("select 1..64 recorded v2 ticks")
                if args.diff:
                    result = public_objects.compare_frames(trace, args.trace.parent, args.object, lo, hi,
                                                           args.component, args.select, args.generation)
                    print(adapters.canonical(result))
                    return
                for index in range(lo, min(hi+1, len(ticks))):
                    print(adapters.canonical(public_objects.snapshot(trace, args.object, index)))
                return
            if args.timeline or args.breakpoint is not None:
                for row in recordings.timeline(trace, lo, hi, args.breakpoint):
                    if args.select:
                        row["streams"] = [s for s in row["streams"] if s["stream"] in args.select]
                    print(adapters.canonical(row))
                return
            samples = list(recordings.samples(trace, lo, hi, args.stream))
            if not samples:
                raise ValueError("no samples in requested stream and range")
            if args.list:
                print(json.dumps(sorted({sample["stream"] for sample in samples})))
                return
            for sample in samples:
                print(json.dumps(sample))
            return
        if args.adapter and not config and trace.get("trace_schema"):
            schema = trace["trace_schema"]
            scenarios.validate_schema(schema)
        if config and trace.get("trace_schema") != schema:
            raise diagnostics.failure("stale_schema", "trace schema differs from project registration")
        if config:
            scenarios.validate_count(config, trace["inputs"])
            if adapters.canonical(trace.get("indexed_frame")) != adapters.canonical(config.get("indexed_frame")):
                raise ValueError("indexed_frame differs from project registration")
        if "object_schema_sha256" in trace or schema and schema.get("presets"):
            import public_objects
            _, presets = public_objects.verify(trace)
            for label in schema.get("identities", {}):
                public_objects.history(trace, label)
            if not args.allow_tuning and any(name in presets for name in trace["inputs"]):
                raise ValueError("recorded presets require --allow-tuning")
        start = args.from_tick
        if not 0 <= start < len(ticks) or (legacy and start):
            raise ValueError("no resume checkpoint for requested tick")
        result = launch(directory, app, trace["inputs"], args.adapter, start,
                        ticks[start - 1] if start else None, cwd=cwd, schema=schema,
                        timeout_ms=args.timeout_ms or lifecycle.DEFAULT_MS)
        if not legacy and not start and adapters.canonical(trace["initial"]) != adapters.canonical(result["initial"]):
            raise diagnostics.failure("replay_diverged", "initial state hash mismatch",
                                      component="initial", tick=None, streams=[])
        fields = ("sample",) if legacy else ("snapshot", "streams")
        for i, (expected, actual) in enumerate(zip(ticks[start:], result["ticks"], strict=True), start):
            for key in ("tick", "input_hash", "state_hash", *fields):
                if adapters.canonical(expected[key]) != adapters.canonical(actual[key]):
                    names = []
                    if schema and not legacy:
                        left, right = [diagnose.project(row, schema["streams"]) for row in (expected, actual)]
                        names = [name for name in left
                                 if adapters.canonical(left[name]) != adapters.canonical(right[name])]
                    raise diagnostics.failure("replay_diverged", f"{key} mismatch at tick {i}",
                                              tick=i, component=key, streams=names)
        print(f"verified {len(result['ticks'])} ticks starting at {start}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, ImportError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(f"bloodsport: {err}")
