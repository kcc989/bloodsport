"""Read-only comparison of separately replayed, application-defined sweep trials."""
from fractions import Fraction
import re

import audit
from adapters import canonical
import film
from parity import sha
import scenarios
import sweep
from session_export import read, sha as file_sha

FORMAT = "bloodsport.sweep-compare.1"


def verify_frame(folder, index, tick, item):
    name = f"{index:02d}-{tick:02d}.png"
    path = folder / name
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 8 << 20:
        raise ValueError("missing or oversized sweep capture")
    pixels = film.decode(path, file_sha(path.read_bytes()))
    expected = dict(file=name, tick=tick, size=pixels.size, rgba_sha256=file_sha(pixels.tobytes()))
    if canonical(expected) != canonical(item):
        raise ValueError("sweep capture does not match verified frame")


def load(folder, suite_path):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("expected a local sweep directory")
    suite = read(suite_path, 1 << 20)
    report = read(folder / "report.json", 1 << 20)
    try:
        receipt = read(folder / "receipt.json", 65536)
        binding = sweep.receipt(receipt)
    except (OSError, KeyError, ValueError, TypeError) as err:
        raise ValueError("missing or invalid sweep receipt") from err
    if binding["suite_sha256"] != sha(suite):
        raise ValueError("suite differs from recorded registration")
    if receipt.get("evidence_sha256") != sha([binding, report]):
        raise ValueError("missing or altered sweep evidence, re-record with the current CLI")
    plan = binding["plan"]
    spec = sweep.validate(plan, suite)
    metric = suite["trace_schema"]["streams"][plan["metric"]]
    rows = report["trials"]
    if (type(rows) is not list or len(rows) != len(plan["candidates"])*len(plan["seeds"])
            or report["fresh_baseline"] is not True or report["format"] != sweep.FORMAT
            or canonical(report["plan"]) != canonical(plan)):
        raise ValueError("invalid sweep report")
    indexed = {}
    for index, row in enumerate(rows):
        if type(row) is not dict:
            raise ValueError("invalid sweep trial")
        seed = plan["seeds"][index // len(plan["candidates"])]
        name = plan["candidates"][index % len(plan["candidates"])]
        inputs = [spec["setup"], name, *audit.generate({"inputs": spec["corpus"]}, seed, plan["steps"])]
        keys = {"seed", "preset", "inputs_sha256", "result_sha256", "value", "frames"}
        if "timeline" in spec:
            keys.add("timeline")
            sweep.check_timeline(row.get("timeline"), plan, suite, row["value"])
        if (set(row) != keys
                or type(row["seed"]) is not int or (seed, name) != (row["seed"], row["preset"])
                or row["inputs_sha256"] != sha(inputs) or not re.fullmatch("[0-9a-f]{64}", row["result_sha256"])
                or type(row["value"]) not in scenarios.TYPES[metric["type"]] or abs(row["value"]) >= 2**53
                or type(row["frames"]) is not list or len(row["frames"]) != len(plan["frames"])):
            raise ValueError("invalid trial or regenerated inputs differ")
        for tick, item in zip(plan["frames"], row["frames"]):
            verify_frame(folder, index, tick, item)
        indexed[seed, name] = dict(row, actions=inputs)
    if (canonical(sweep.rank(plan, rows)) != canonical(report["ranking"])
            or sweep.results_digest(rows) != binding["results_sha256"]):
        raise ValueError("sweep scores differ from receipt")
    identity = dict(receipt_sha256=sha(receipt), suite_sha256=sha(suite),
                    baseline_sha256=binding["baseline_sha256"],
                    provenance_sha256=binding["provenance_sha256"], adapter_sha256=binding["adapter_sha256"],
                    timeline=spec.get("timeline", []), object=spec["object"], generation=plan["generation"],
                    metric=plan["metric"], definition={k: metric[k] for k in ("kind", "type", "per_tick")},
                    metric_sha256=sha(metric), revision=plan["revision"], direction=plan["direction"])
    return plan, indexed, identity


def delta(old, new):
    return float(Fraction(str(new)) - Fraction(str(old)))


def divergence(x, y, metric):
    first = first_metric = None
    for tick, (a, b) in enumerate(zip(x["timeline"], y["timeline"])):
        changes = {key: dict(baseline=a[key], candidate=b[key], delta=delta(a[key], b[key]))
                   for key in sorted(a) if a[key] != b[key]}
        if not changes:
            continue
        event = dict(tick=tick, action=x["actions"][tick], changes=changes)
        if first is None:
            first = event
        if metric in changes:
            first_metric = event
            break
    return dict(first_public=first, first_metric=first_metric)


def compare(left, right):
    a, before, old = left
    b, after, new = right
    issues = []
    coverage = {}
    for field in ("candidates", "seeds"):
        removed = sorted(set(a[field]) - set(b[field]))
        added = sorted(set(b[field]) - set(a[field]))
        if removed or added:
            issues.append(field)
            coverage[field] = dict(missing=removed, added=added)
    if old["metric"] != new["metric"] or old["metric_sha256"] != new["metric_sha256"]:
        issues.append("metric_schema")
    if old["suite_sha256"] != new["suite_sha256"]:
        issues.append("registration")
    for field in ("generation", "direction", "steps", "frames"):
        if a[field] != b[field]:
            issues.append(field)
    result = dict(format=FORMAT, baseline=old, candidate=new, incompatible=issues, coverage=coverage)
    if issues:
        return dict(result, status="incompatible")
    trials = []
    for key in sorted(before):
        x, y = before[key], after[key]
        if x["inputs_sha256"] != y["inputs_sha256"]:
            raise ValueError("paired trial inputs differ")
        frames = [dict(tick=i["tick"], baseline=i, candidate=j, changed=(i["size"], i["rgba_sha256"]) !=
                       (j["size"], j["rgba_sha256"])) for i, j in zip(x["frames"], y["frames"])]
        trials.append(dict(seed=key[0], preset=key[1], inputs_sha256=x["inputs_sha256"],
                           baseline=x["value"], candidate=y["value"], delta=delta(x["value"], y["value"]),
                           observation_changed=x["result_sha256"] != y["result_sha256"], frames=frames))
        if old["timeline"]:
            trials[-1].update(divergence(x, y, old["metric"]))
    means = []
    for name in sorted(a["candidates"]):
        group = [r for r in trials if r["preset"] == name]
        first, second = [sum(Fraction(str(row[k])) for row in group)/len(group) for k in ("baseline", "candidate")]
        means.append(dict(preset=name, baseline=float(first), candidate=float(second), delta=float(second-first)))
    changed = sum(row["baseline"] != row["candidate"] for row in trials)
    observations = sum(row["observation_changed"] for row in trials)
    pixels = sum(frame["changed"] for row in trials for frame in row["frames"])
    status = ("metric_changed" if changed else "observations_changed" if observations else
              "frames_changed" if pixels else "equal")
    return dict(result, status=status, changed_scores=changed, changed_observations=observations,
                changed_frames=pixels, means=means, trials=trials)


def run(args):
    if args.mask or args.edge_tolerance or args.channel_tolerance:
        raise ValueError("sweep comparison requires exact frame digests")
    left, right = args.sweeps
    result = compare(load(args.baseline, left), load(args.candidate, right))
    result["sha256"] = sha(result)
    text = canonical(result)
    if args.output:
        args.output.mkdir(mode=0o700)
        (args.output / "comparison.json").write_text(text + "\n")
    print(text)
    return int(result["status"] != "equal")
