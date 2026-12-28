"""Opt-in supervised audit cases. Only registered observations enter the witness."""
import json
import re
import shutil

import audit
from adapters import canonical
from diagnose import digest, write
import diagnostics
import lifecycle
import parity

FORMAT = "bloodsport.runtime-case.1"
REASONS = {"application_crash", "application_exit", "browser_error", "malformed_stream", "output_limit"}


class Inconclusive(Exception):
    """Stop the search when a deadline leaves a smaller candidate unresolved."""


def identity(app):
    files = {p: digest(app.folder / p) for p in ["bloodsport.json", *app.config["isolated_sources"]]}
    return parity.sha([files, app.info["driver_sha256"], app.backend])


def load(path, app, exact):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16384:
        raise ValueError("expected bounded runtime case")
    envelope = json.loads(path.read_bytes())
    case = envelope["case"]
    keys = {"format", "contract", "source", "backend", "timeout_ms", "retries", "seed", "steps",
            "indices", "inputs", "result"}
    if (type(case) is not dict or set(case) != keys or set(envelope) != {"case", "sha256"}
            or parity.sha(case) != envelope["sha256"] or case["format"] != FORMAT):
        raise ValueError("corrupt runtime case")
    if case["contract"] != app.key or case["backend"] != app.backend:
        raise diagnostics.failure("stale_schema", "runtime case needs the recorded backend and contract")
    if not re.fullmatch("[0-9a-f]{64}", case["source"]) or (exact and case["source"] != identity(app)):
        raise ValueError("changed sources or driver, use --recheck for a repair")
    seed, steps, indices = case["seed"], case["steps"], case["indices"]
    audit.validate_seed(seed)
    if (type(steps) is not int or not 1 <= steps <= 32 or type(indices) is not list
            or not 1 <= len(indices) <= steps or any(type(i) is not int or not 0 <= i < steps for i in indices)
            or indices != sorted(set(indices)) or type(case["retries"]) is not int
            or not 1 <= case["retries"] <= 3 or type(case["timeout_ms"]) is not int
            or not 100 <= case["timeout_ms"] <= 20000):
        raise ValueError("invalid runtime case limits")
    full = audit.generate(app.spec, seed, steps)
    if [full[i] for i in indices] != case["inputs"]:
        raise ValueError("runtime inputs differ from seeded selection")
    result = case["result"]
    if (type(result) is not dict or set(result) != {"reason", "detail", "frames"}
            or result["reason"] not in REASONS or type(result["frames"]) is not list
            or not 1 <= len(result["frames"]) <= len(indices)
            or any(not re.fullmatch("[0-9a-f]{64}", h) for h in result["frames"])):
        raise ValueError("invalid public runtime evidence")
    reason, detail = result["reason"], result["detail"]
    if reason == "output_limit":
        valid = detail in ("stdout", "stderr", "line")
    elif reason == "application_exit" or (reason == "application_crash" and app.backend == "native"):
        valid = type(detail) is int and 1 <= detail <= 255
    else:
        valid = detail is None
    if (not valid or (reason == "browser_error" and app.backend != "web")
            or (reason in ("application_exit", "output_limit") and app.backend != "native")):
        raise ValueError("invalid runtime failure signature")
    return case


def signature(result, indices):
    """Retain the next unconfirmed source position, including the post-output boundary."""
    frames = result["frames"]
    boundary = indices[len(frames)] if len(frames) < len(indices) else None
    return result["reason"], result["detail"], boundary, frames[-1] if frames else None


def observe(app, seed, inputs):
    public = {}
    violation = None
    with diagnostics.silent_trial():
        try:
            row = app.run(seed, inputs, public)[0]
            reason, detail = ("invariant_failed" if row["first"] else "passed"), row["first"]
            if row["first"]:
                violation = row["failures"][row["first"]]["tick"]
        except lifecycle.Failure as err:
            reason = err.reason
            detail = next((err.details[k] for k in ("signal", "exit_code", "channel") if k in err.details), None)
            last = err.details["last_confirmed_tick"]
            if len(public) != (0 if last is None else last + 1):
                raise ValueError("unconfirmed public progress")
    if any(sorted(fields) != app.selected for fields in public.values()):
        raise ValueError("incomplete public evidence")
    return reason, detail, public, violation


def run(args, tmp, seeds, steps, budget):
    if args.against or len(seeds) != 1:
        raise ValueError("runtime reduction takes one seed and one project")
    saved = args.replay or args.recheck
    if saved and (args.timeout_ms is not None or args.retries is not None):
        raise ValueError("runtime replay supplies its own deadline and retries")
    retries = 1 if args.retries is None else args.retries
    timeout = args.timeout_ms or (20000 if args.backend == "web" else 3000)
    if not 1 <= retries <= 3 or timeout > 20000 or timeout * (budget + 2 * (retries + 1)) > 480000:
        raise ValueError("use 1..3 retries, at most 20000 ms per trial and 480000 ms total trial allowance")
    app = audit.App(args.project, tmp / "candidate", args.backend, timeout)
    source = identity(app)
    seed = seeds[0]
    if saved:
        case = load(saved, app, bool(args.replay))
        app.timeout_ms, retries = case["timeout_ms"], case["retries"]
        seed, steps, indices = case["seed"], case["steps"], case["indices"]
    else:
        indices = list(range(steps))
    names = audit.generate(app.spec, seed, steps)
    history = []

    def trial(which):
        reason, detail, public, _ = observe(app, seed, [names[i] for i in which])
        frames = [parity.sha(public[i]) for i in range(len(public))]
        history.append(dict(indices=list(which), reason=reason, detail=detail, confirmed=len(frames)))
        return dict(reason=reason, detail=detail, frames=frames)

    def finish(status, exit_code, proof=None, minimal=False):
        if identity(app) != source:
            raise ValueError("application sources changed during trials")
        out = tmp / "result"
        out.mkdir()
        report = dict(format=FORMAT, status=status, seed=seed, backend=app.backend, source=source,
                      timeout_ms=app.timeout_ms, retries=retries, budget=0 if saved else budget,
                      trials=history, attempts=attempts, minimal_in_prefix=minimal)
        path = None
        if proof is not None:
            if saved:
                path = saved
            else:
                path = args.output / "failure.json"
                write(out / "failure.json", dict(case=proof, sha256=parity.sha(proof)))
            report.update(indices=proof["indices"], inputs=proof["inputs"])
        write(out / "report.json", report)
        shutil.copytree(out, args.output)
        print(canonical(report))
        if exit_code:
            last = history[-1]
            diagnostics.note(status, "Review the supervised runtime trial report.", seed=seed,
                             reason=last["reason"], detail=last["detail"], backend=app.backend,
                             last_confirmed_tick=last["confirmed"] - 1 if last["confirmed"] else None,
                             case=path.absolute() if path else None, report=(args.output / "report.json").absolute())
        return exit_code

    attempts = 0
    baseline = trial(indices)
    for _ in range(retries):
        if trial(indices) != baseline:
            return finish("runtime_unstable", 2)
    if baseline["reason"] == "application_timeout":
        return finish("runtime_timeout", 2)
    if args.replay:
        if baseline != case["result"]:
            return finish("runtime_diverged", 2)
        return finish("runtime_reproduced", 1, case)
    if baseline["reason"] == "passed":
        return finish("passed", 0)
    if args.recheck:
        return finish("runtime_unresolved", 1, case)
    if not baseline["frames"] or baseline["reason"] not in REASONS:
        return finish("runtime_unconfirmed", 2)

    target = signature(baseline, indices)
    chosen = baseline
    prefix = min(steps, len(baseline["frames"]) + 1)

    def accepts(which):
        nonlocal chosen, attempts
        attempts += 1
        result = trial(which)
        if result["reason"] == "application_timeout":
            raise Inconclusive
        if signature(result, which) != target:
            return False
        chosen = result
        return True

    # A stream can buffer output. Verify truncation, never assume causation.
    try:
        if prefix < steps and budget and accepts(indices[:prefix]):
            indices = indices[:prefix]
        indices, _, minimal = audit.minimize(len(indices), budget - attempts, accepts)
    except Inconclusive:
        return finish("runtime_unstable", 2)
    for _ in range(retries + 1):
        if trial(indices) != chosen:
            return finish("runtime_unstable", 2)
    proof = dict(format=FORMAT, contract=app.key, source=source, backend=app.backend, seed=seed, steps=steps,
                 indices=indices, inputs=[names[i] for i in indices], result=chosen,
                 timeout_ms=app.timeout_ms, retries=retries)
    return finish("runtime_reproduced", 1, proof, minimal)
