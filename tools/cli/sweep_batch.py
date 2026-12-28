"""Bounded per-preset batches over verified sweep seeds."""
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

from adapters import canonical
from parity import sha
from session_export import read
import sweep_pixels
import sweep_reduce

FORMAT = "bloodsport.sweep-visual-batch.1"


def summarize(records, pending):
    groups = {}
    passing = []
    for row in records:
        signature = row["signature"]
        if signature is None:
            passing.append(row["seed"])
            continue
        key = sha(signature)
        groups.setdefault(key, []).append(row["seed"])
    repeated, unique, unresolved = [], [], []
    for key, seeds in sorted(groups.items()):
        group = dict(signature_sha256=key, seeds=seeds, representative=seeds[0])
        if len(seeds) > 1:
            repeated.append(group)
        elif pending:
            unresolved.append(group)
        else:
            unique.append(group)
    return dict(status="inconclusive_budget" if pending else "complete", unchecked=pending,
                no_failure=passing, matched_groups=repeated, unique_failures=unique,
                provisional_singletons=unresolved)


def member(seed, label, trial, source):
    pixels = sweep_pixels.pixel_signature(trial["pixels"]["frames"], source["actions"],
                                          trial["renderer_sha256"], trial["policy"])
    signature = None
    if pixels:
        sample = source["timeline"][pixels["source_tick"]]
        signature = dict(public_sha256=sha(sample), pixels=pixels)
    return dict(seed=seed, receipt=label+"/reduction.json", receipt_sha256=trial["sha256"],
                status=trial["diagnosis"]["status"], signature=signature)


def run(args):
    if (not args.visual_only or args.attempts is not None or not 1 <= args.batch_limit <= 4
            or not args.allow_tuning or not args.roots or not args.suite or not args.preset):
        raise ValueError("use --visual-only --batch-limit 1..4 --preset --suite --roots --allow-tuning without --attempts")
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new batch output")
    sides = sweep_reduce.load_pair(args)
    plan = sides[0][0]
    if args.preset not in plan["candidates"] or not plan["frames"]:
        raise ValueError("select a recorded preset with selected captures")
    seeds = sorted(plan["seeds"])
    selected, pending = seeds[:args.batch_limit], seeds[args.batch_limit:]
    report = dict(format=FORMAT, preset=args.preset, limit=args.batch_limit, paired_trials=len(selected),
                  baseline=sides[0][2], candidate=sides[1][2], selected=selected)
    if args.verify:
        expected = read(args.verify, 1 << 20)
        if (type(expected) is not dict or expected.pop("sha256", None) != sha(expected)
                or any(canonical(expected.get(k)) != canonical(v) for k,v in report.items())):
            raise ValueError("invalid batch receipt or changed source or budget")
    records = []
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp)/"batch"
        stage.mkdir(mode=0o700)
        for seed in selected:
            label = f"seed-{seed}"
            verify = args.verify.parent/label/"reduction.json" if args.verify else None
            if verify and verify.parent.is_symlink():
                raise ValueError("expected a local seed receipt")
            child = Namespace(**dict(vars(args), seed=seed, output=stage/label, verify=verify))
            trial = sweep_reduce.diagnose(child, sides)
            for key in ("renderer_sha256", "policy"):
                if report.setdefault(key, trial[key]) != trial[key]:
                    raise ValueError("renderer or policy changed during batch")
            records.append(member(seed, label, trial, sides[0][1][seed, args.preset]))
        report.update(records=records, **summarize(records, pending))
        if args.verify and canonical(report) != canonical(expected):
            raise ValueError("batch replay differs from receipt")
        report["sha256"] = sha(report)
        text = canonical(report)
        (stage/"batch.json").write_text(text+"\n")
        stage.rename(args.output)
    print(text)
