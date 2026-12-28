"""Local, opt-in reduction of a verified pair of public sweep timelines."""
from pathlib import Path
from tempfile import TemporaryDirectory

import audit
from adapters import canonical
from parity import sha
from session_export import read, sha as file_sha
import sweep
import sweep_compare

FORMAT = "bloodsport.sweep-reduction.1"


def outcome(rows, metric):
    first = sweep_compare.divergence(*rows, metric)
    return dict(**first, final=[row["value"] for row in rows],
                results=[row["result_sha256"] for row in rows],
                timeline_sha256=[sha(row["timeline"]) for row in rows])


def signature(result):
    # Deletion can move a divergence, but cannot change its action or observed values.
    events = [result[k] for k in ("first_public", "first_metric")]
    return canonical([result["final"], *[e and [e["action"], e["changes"]] for e in events]])


def load_pair(args):
    sides = [sweep_compare.load(folder, args.suite) for folder in args.sweeps]
    comparison = sweep_compare.compare(*sides)
    if comparison["incompatible"] or not comparison["baseline"]["timeline"]:
        raise ValueError("expected compatible sweeps with public timelines")
    return sides


def run(args):
    print(canonical(diagnose(args)))


def diagnose(args, sides=None):
    if args.visual_only:
        args.pixels = True
    elif args.mask or args.channel_tolerance:
        raise ValueError("mask and channel tolerance require --visual-only")
    minimize_pixels = args.visual_only and args.attempts is not None
    budget = 4 if args.attempts is None else args.attempts
    timeout = 30000 if args.timeout_ms is None else args.timeout_ms
    if not (args.allow_tuning and args.roots and args.suite and args.preset and args.seed is not None):
        raise ValueError("paired reduction requires --allow-tuning --roots --suite --preset --seed")
    if not 0 <= budget <= 8 or not 1 <= timeout <= 60000:
        raise ValueError("expected 0..8 attempts and 1..60000 ms per command")
    if not 0 <= args.edge_tolerance <= 8 or (args.edge_tolerance and not args.pixels):
        raise ValueError("expected --pixels with edge tolerance in 0..8")
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new reduction output")
    expected = read(args.verify, 1 << 20) if args.verify else None
    if args.verify:
        if type(expected) is not dict or expected.pop("sha256", None) != sha(expected):
            raise ValueError("invalid reduction receipt")
    if sides is None:
        sides = load_pair(args)
    key = (args.seed, args.preset)
    plan = sides[0][0]
    if key not in sides[0][1]:
        raise ValueError("trial absent from sweep")
    if args.pixels:
        import sweep_pixels
        if not plan["frames"]:
            raise ValueError("select sweep frames before requesting reduced pixels")
    if args.verify:
        if args.pixels != ("pixels" in expected):
            raise ValueError("reduction pixel settings differ")
        if args.pixels:
            sweep_pixels.verify(args.verify.parent, expected["pixels"], expected["kept"], plan)
            if args.edge_tolerance != expected["pixels"]["edge_tolerance"]:
                raise ValueError("reduction edge tolerance differs")
    source = [s[1][key] for s in sides]
    original = outcome(source, plan["metric"])
    policy = None
    if args.visual_only:
        if original["first_public"]:
            raise ValueError("visual-only requires matching public observations")
        policy = sweep_pixels.visual_policy(args, source)
    elif not original["first_public"]:
        raise ValueError("no public divergence for this trial")
    suite = read(args.suite, 1 << 20)
    spec = suite["record_sweep"]
    roots = [root.resolve(strict=True) for root in args.roots]
    adapter = args.adapter.resolve(strict=True)
    identities = [s[2] for s in sides]
    if any(sha(suite) != pin["suite_sha256"] or file_sha(adapter.read_bytes()) != pin["adapter_sha256"]
           for pin in identities):
        raise ValueError("registration or adapter drift")
    inputs = source[0]["actions"][2:]
    if any(action not in spec["corpus"] for action in inputs):
        raise ValueError("expected registered corpus inputs")
    report = dict(format=FORMAT, seed=args.seed, preset=args.preset, metric=plan["metric"],
                  baseline=identities[0], candidate=identities[1], original=original,
                  inputs_sha256=source[0]["inputs_sha256"], budget=budget, timeout_ms=timeout)
    if policy:
        report.update(format="bloodsport.sweep-visual.1", policy=policy[1])
        if minimize_pixels:
            report["format"] = "bloodsport.sweep-visual-reduction.1"
        else:
            del report["budget"]
    if args.verify and any(canonical(expected.get(k)) != canonical(v) for k, v in report.items()):
        raise ValueError("reduction source or settings changed")

    def check_builds():
        for root, pin in zip(roots, identities):
            expected_build = pin["baseline_sha256"], pin["provenance_sha256"]
            if (file_sha(adapter.read_bytes()) != pin["adapter_sha256"]
                    or sweep.probe(adapter, suite, spec, plan, root, timeout) != expected_build):
                raise ValueError("stale build or setup for paired reduction")

    def run_pair(indices, stage=None):
        actions = [inputs[i] for i in indices]
        rows = []
        with TemporaryDirectory() as tmp:
            registration = Path(tmp)/"suite.json"
            registration.write_text(canonical(suite))
            for i, (root, pin) in enumerate(zip(roots, identities)):
                trace, views, value = sweep.trial_run(adapter, registration, Path(tmp)/str(i), spec, plan,
                    args.preset, actions, pin["baseline_sha256"], pin["provenance_sha256"], pin, i, root, timeout)
                samples = [{k: v["fields"][k] for k in spec["timeline"]} for v in views]
                sweep.check_timeline(samples, dict(plan, steps=len(actions)), suite, value)
                rows.append(dict(actions=trace["inputs"], timeline=samples, value=value,
                                 captures=[v["frame_sha256"] for v in views],
                                 renderer=trace["provenance"].get("renderer"),
                                 result_sha256=sweep.observation_digest(views)))
            result = outcome(rows, plan["metric"])
            if args.pixels and (stage is not None or minimize_pixels):
                renderer = sweep_pixels.renderer_pin(rows) if policy else None
                evidence = sweep_pixels.capture(stage or Path(tmp), Path(tmp), rows, source, indices, plan,
                                                args.edge_tolerance, policy, full=len(indices) == len(inputs))
                if stage is not None:
                    report["pixels"] = evidence
                if policy:
                    diagnosis = sweep_pixels.diagnosis(evidence["frames"], rows[0]["actions"])
                    if stage is not None:
                        report.update(renderer_sha256=renderer, diagnosis=diagnosis)
                    if minimize_pixels:
                        result.update(public_match=sweep_pixels.retained_observations(rows, source, indices),
                                      pixel_signature=sweep_pixels.pixel_signature(evidence["frames"],
                                          rows[0]["actions"], renderer, policy[1]),
                                      evidence_sha256=sha(evidence), diagnosis=diagnosis)
        return result

    check_builds()
    full = list(range(len(inputs)))
    accepted = original
    if not policy or minimize_pixels:
        fresh = run_pair(full)
        if canonical({k: fresh[k] for k in original}) != canonical(original):
            raise ValueError("fresh pair differs from source evidence")
        if minimize_pixels:
            if not fresh["public_match"] or not fresh["pixel_signature"]:
                raise ValueError("expected a reproducible visual difference outside the selected policy")
            report["visual_source"] = accepted = fresh
    trials = []

    def accepts(indices):
        nonlocal accepted
        pair = run_pair(indices)
        if minimize_pixels:
            match = pair["public_match"] and pair["pixel_signature"] == report["visual_source"]["pixel_signature"]
        else:
            match = signature(pair) == signature(original)
        trials.append(dict(indices=list(indices), matched=match, outcome_sha256=sha(pair)))
        if match:
            accepted = pair
        return match

    kept = full
    if not policy or minimize_pixels:
        kept, attempts, complete = audit.minimize(len(inputs), budget, accepts)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp)/"proof"
        stage.mkdir(mode=0o700)
        if canonical(run_pair(kept, stage)) != canonical(accepted):
            raise ValueError("reduced pair failed fresh confirmation")
        check_builds()
        report.update(kept=kept)
        if not policy or minimize_pixels:
            report.update(reduced=accepted, attempts=attempts, trials=trials, shortest_verified=complete,
                          scope="nonempty ordered subsequences after fixed setup and preset",
                          reduced_inputs_sha256=sha([spec["setup"], args.preset, *[inputs[i] for i in kept]]))
        if args.verify and canonical(report) != canonical(expected):
            raise ValueError("reduction replay differs from receipt")
        report["sha256"] = sha(report)
        text = canonical(report)
        (stage/"reduction.json").write_text(text+"\n")
        stage.rename(args.output)
    return report
