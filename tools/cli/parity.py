"""Sample ordered application observations and find their first difference."""
import hashlib
import json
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
