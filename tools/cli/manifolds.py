"""Compare complete solver contact streams without assigning persistent point IDs."""
from html import escape
import hashlib
import json
import math
import re

from adapters import FORMAT, canonical
from recordings import ticks
from timeline import HEADER

FIELDS = ("x", "y", "z", "nx", "ny", "nz", "separation", "friction", "restitution")


def matches(left, right, compatible):
    """Find a bijection, including cases where a greedy nearest match fails."""
    if len(left) != len(right):
        return False
    edges = [[j for j, b in enumerate(right) if compatible(a, b)] for a in left]
    owners = {}

    def assign(i, seen):
        for j in edges[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owners or assign(owners[j], seen):
                owners[j] = i
                return True
        return False

    return all(assign(i, set()) for i in range(len(left)))


def agree(left, right, atol):
    if left == right:
        return True
    if not atol:
        return False

    def close(a, b):
        return all(abs(a[key] - b[key]) <= atol for key in FIELDS)

    return matches(left, right, lambda a, b: matches(a, b, close))


def groups(tick):
    def one(name):
        values = [row["value"] for row in tick["streams"] if row["stream"] == name
                  and row["tick"] == tick["tick"]]
        if len(values) != 1:
            raise ValueError(f"expected one {name} at input {tick['tick']}")
        return values[0]

    patches = one("contact.manifolds")
    frame, count = one("sim.frame"), one("contact.count")
    if (type(frame) is not int or frame < 0 or type(count) is not int or not 0 <= count <= 64
            or not isinstance(patches, list) or len(patches) > count
            or any(not isinstance(g, list) or not g for g in patches)
            or sum(map(len, patches)) != count):
        raise ValueError("invalid contact cardinality or frame")
    for group in patches:
        for point in group:
            if (type(point) is not dict or set(point) != set(FIELDS)
                    or any(type(v) not in (float, int) or not -3.41e38 <= v <= 3.41e38
                           for v in point.values())):
                raise ValueError("invalid contact point")
    key = lambda p: tuple(p[k] for k in FIELDS)
    return frame, sorted([sorted(group, key=key) for group in patches],
                         key=lambda group: [key(p) for p in group])


def pose(tick):
    result = {}
    for name in ("x", "y", "z", "qx", "qy", "qz", "qw"):
        stream = "pose." + name
        values = [row["value"] for row in tick["streams"]
                  if row["stream"] == stream and row["tick"] == tick["tick"]]
        if (len(values) != 1 or type(values[0]) not in (int, float)
                or not -3.41e38 <= values[0] <= 3.41e38):
            raise ValueError(f"expected one finite {stream} at input {tick['tick']}")
        result[stream] = values[0]
    return result


def read(path, graph, include_pose):
    data = path.read_bytes()
    trace = json.loads(data)
    rows = ticks(trace)
    scene = trace["provenance"]["sha256"][graph]
    if (trace["format"] != FORMAT or not re.fullmatch("[a-f0-9]{64}", scene)
            or len(rows) > 64):
        raise ValueError("expected a graph digest and 1..64 play observations")
    identity = dict(graph=scene, example=trace["example"], schema=trace["trace_schema"]["id"],
                    inputs=trace["inputs"])
    source = dict(trace_sha256=hashlib.sha256(data).hexdigest(), adapter_sha256=trace["adapter_sha256"],
                  provenance=trace["provenance"])
    return identity, source, [(groups(row), pose(row) if include_pose else {}) for row in rows]


def compare(args):
    if any(t is not None and (not math.isfinite(t) or t < 0) for t in (args.atol, args.pose_atol)):
        raise ValueError("expected a finite nonnegative tolerance")
    identity, source, baseline = read(args.baseline, args.graph, args.pose_atol is not None)
    other, target, candidate = read(args.candidate, args.graph, args.pose_atol is not None)
    if canonical(identity) != canonical(other):
        raise ValueError("graph, application, schema or input mismatch")
    report = dict(graph=args.graph, baseline=source, candidate=target, atol=args.atol,
                  pose_atol=args.pose_atol, first_failure=None, exact=True, ticks=[])
    html = [HEADER, "<h1>Contact comparison</h1>", f"<p>Absolute tolerance {args.atol}</p>"]
    if args.pose_atol is not None:
        html.append(f"<p>Absolute tolerance per pose component {args.pose_atol}</p>")
    for i, (reference, actual) in enumerate(zip(baseline, candidate, strict=True)):
        (frame, a), left = reference
        (observed, b), right = actual
        errors = {key: abs(left[key]-right[key]) for key in left if left[key] != right[key]}
        exact = frame == observed and a == b and not errors
        ok = (frame == observed and agree(a, b, args.atol)
              and all(delta <= args.pose_atol for delta in errors.values()))
        report["exact"] &= exact
        entry = dict(tick=i, frame=frame, candidate_frame=observed, accepted=ok, exact=exact,
                     points=sum(map(len, a)), groups=len(a), command=identity["inputs"][i])
        report["ticks"].append(entry)
        label = "Exact" if exact else "Within tolerance" if ok else "Mismatch"
        style = "pass" if ok else "fail"
        html.append(f'<article id="t{i}"><h2 class="{style}">Input {i} · {label}</h2>'
                    f'<p>Frame {frame} / {observed} · {entry["points"]} reference points</p>'
                    f'<code>{escape(canonical(entry["command"]))}</code>')
        if errors:
            entry["pose"] = {key: dict(expected=left[key], actual=right[key], absolute_error=delta)
                             for key, delta in errors.items()}
            html.append(f'<pre>{escape(json.dumps(entry["pose"], indent=2))}</pre>')
        if a != b:
            entry.update(expected=a, actual=b)
            for heading, values in (("Expected", a), ("Observed", b)):
                html.append(f"<h3>{heading}</h3><pre>{escape(json.dumps(values, indent=2))}</pre>")
        if not ok and report["first_failure"] is None:
            report["first_failure"] = i
            html.insert(2, f'<a class="fail" href="#t{i}">First failure at input {i}</a>')
        html.append("</article>")
    args.output.mkdir(parents=True)
    (args.output / "timeline.html").write_text("\n".join(html))
    (args.output / "comparison.json").write_text(canonical(report) + "\n")
    print(json.dumps(dict(ticks=len(baseline), exact=report["exact"], first_failure=report["first_failure"])))
    return int(report["first_failure"] is not None)
