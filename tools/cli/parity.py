"""Compare ordered application observations independently of their payload shape."""
import hashlib
import json
import math
import platform
import subprocess
import time

from adapters import canonical

FORMAT = "bloodsport.samples.v1"


def sha(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def validate(report):
    if report["format"] != FORMAT or not report["schema"] or not isinstance(report["schema"], str):
        raise ValueError("invalid scenario report")
    build = report["provenance"]["build"]
    if not isinstance(build, (dict, str)) or not build:
        raise ValueError("missing build provenance")
    for key in ("backend", "adapter", "driver"):
        if not isinstance(report["provenance"][key], str) or not report["provenance"][key].strip():
            raise ValueError(f"missing {key} provenance")
    if (not isinstance(report["inputs"], list) or not isinstance(report["snapshots"], list)
            or len(report["inputs"]) != len(report["snapshots"])
            or not 1 <= len(report["inputs"]) <= 100000):
        raise ValueError("expected one snapshot per input")
    for key in ("inputs", "snapshots"):
        if report[key + "_sha256"] != sha(report[key]):
            raise ValueError(f"invalid {key} hash")
    return report


def sample(adapter, backend, source, output):
    inputs = json.loads(source.read_bytes())
    if isinstance(inputs, dict):
        inputs = validate(inputs)["inputs"]
    if type(inputs) is not list or not 1 <= len(inputs) <= 100000:
        raise ValueError("expected 1..100000 ordered inputs")
    adapter = adapter.resolve(strict=True)
    request = dict(format=FORMAT, inputs=inputs, backend=backend, inputs_sha256=sha(inputs))
    payload = canonical(request).encode()
    start = time.perf_counter_ns()
    response = json.loads(subprocess.check_output([adapter], input=payload))
    elapsed = time.perf_counter_ns() - start
    if (response["inputs_sha256"] != request["inputs_sha256"] or response["format"] != FORMAT
            or response["provenance"]["backend"] != backend):
        raise ValueError("adapter response does not match request")
    response.update(inputs=inputs, snapshots_sha256=sha(response["snapshots"]),
                    process_ns=elapsed, host=platform.platform(),
                    adapter_sha256=hashlib.sha256(adapter.read_bytes()).hexdigest())
    validate(response)
    with output.open("x") as file:
        file.write(canonical(response) + "\n")
    print(json.dumps(dict(ticks=len(inputs), **{k: response[k] for k in (
        "schema", "provenance", "inputs_sha256", "snapshots_sha256", "process_ns")})))


def difference(a, b, tolerance, path=()):
    if type(a) is type(b):
        if isinstance(a, dict):
            for key in sorted(a.keys() | b.keys()):
                if key not in a or key not in b:
                    return dict(path=path+(key,), missing="baseline" if key not in a else "candidate")
                mismatch = difference(a[key], b[key], tolerance, path+(key,))
                if mismatch:
                    return mismatch
            return None
        if isinstance(a, list):
            for i, (x, y) in enumerate(zip(a, b)):
                mismatch = difference(x, y, tolerance, path+(i,))
                if mismatch:
                    return mismatch
            if len(a) == len(b):
                return None
            return dict(path=path, baseline_length=len(a), candidate_length=len(b))
        if type(a) is float and tolerance > 0 and abs(a-b) <= tolerance:
            return None
        if canonical(a) == canonical(b):
            return None
    return dict(path=path, baseline=a, candidate=b)


def compare(left, right, tolerance):
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("expected finite nonnegative absolute tolerance")
    a, b = [validate(json.loads(path.read_bytes())) for path in (left, right)]
    if a["schema"] != b["schema"]:
        raise ValueError("incompatible application schemas")
    result = dict(schema=a["schema"], baseline=a["provenance"], candidate=b["provenance"],
                  absolute_tolerance=tolerance, match=False)
    for i in range(max(len(a["inputs"]), len(b["inputs"]))):
        for key in ("inputs", "snapshots"):
            if i >= min(len(a[key]), len(b[key])):
                mismatch = dict(missing="baseline" if i >= len(a[key]) else "candidate")
            else:
                mismatch = difference(a[key][i], b[key][i], tolerance if key == "snapshots" else 0)
            if mismatch:
                print(json.dumps(dict(result, tick=i, field=key, difference=mismatch)))
                return 1
    print(json.dumps(dict(result, match=True, ticks=len(a["inputs"]))))
    return 0


def aggregate(paths):
    """Pool only identical benchmark configurations, including their observed output."""
    import statistics
    groups = {}
    for path in paths:
        report = json.loads(path.read_bytes())
        if report.get("format") == FORMAT:
            validate(report)
            key = {k: report[k] for k in ("schema", "host", "provenance", "inputs_sha256",
                                          "snapshots_sha256", "adapter_sha256")}
            key["scope"] = "sampling process including startup, execution and IO"
            times = [report["process_ns"]]
        else:
            key = {k: report[k] for k in ("name", "system", "machine", "blood", "scope",
                                          "binary_sha256", "input_sha256", "stdout_sha256")}
            key["verified"] = report.get("verified")
            for field in ("workload", "stdin_bytes", "stdout_bytes"):
                if field in report:
                    key[field] = report[field]
            times = report["samples_ns"]
        if type(times) is not list or not times or any(type(t) is not int or t <= 0 for t in times):
            raise ValueError("expected positive integer nanosecond samples")
        groups.setdefault(canonical(key), []).extend(times)
    result = []
    for config, times in sorted(groups.items()):
        times.sort()
        result.append(dict(config=json.loads(config), count=len(times),
                           median_ns=statistics.median(times),
                           p95_ns=times[(95*len(times)-1)//100], min_ns=times[0], max_ns=times[-1]))
    print(json.dumps(result))
