"""Replay browser assertion evidence through a trusted native application."""
import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys

import adapters
import explorer
import parity
import portable


def failure(contract, commands, rows):
    if not isinstance(rows, list) or len(rows) != len(commands):
        raise ValueError("expected one observation for every reduced command")
    tick = 0
    for i, (cmd, row) in enumerate(zip(commands, rows)):
        tick += cmd["steps"]
        if type(row) is not dict:
            raise ValueError("expected observations as objects")
        reason = explorer.check(contract, row, i+1, tick)
        if reason:
            return dict(reason, index=i)
    return None


def mismatch(a, b, fields, tolerance):
    for i, (left, right) in enumerate(zip(a, b, strict=True)):
        for key in sorted(left.keys() | right.keys()):
            if key not in left or key not in right:
                return dict(index=i, field=key, missing="browser" if key not in left else "native")
            x, y = left[key], right[key]
            if (key in fields and type(x) in (float, int) and type(y) in (float, int)
                    and abs(x-y) <= tolerance):
                continue
            diff = parity.difference(x, y, 0)
            if diff:
                return dict(index=i, field=key, difference=diff)


def run(args, folder, config, tmp):
    if not math.isfinite(args.atol) or not 0 <= args.atol <= .01:
        raise ValueError("expected a pixel tolerance from 0 to 0.01")
    if args.raster_mode != "exact" and not args.pixels:
        raise ValueError("--raster-mode requires --pixels")
    if args.output.exists():
        raise ValueError("output must be a new file")
    contract = config["explorer"]
    report, commands, proof = [json.loads((args.bundle / name).read_text())
                               for name in ("report.json", "reduced.json", "reduced-trace.json")]
    if (report["project"] != config["name"] or contract != report["contract"]
            or report["reduced_sha256"] != parity.sha(commands)
            or report["proof_sha256"] != parity.sha(proof)):
        raise ValueError("incompatible project, contract or reduction digest")
    explorer.validate_commands(commands)
    browser = proof["rows"]
    expected = failure(contract, commands, browser)
    if (not expected or expected != dict(proof["failure"], index=proof["index"])
            or expected["index"] != len(commands) - 1):
        raise ValueError("expected a browser range or progress failure at the last command")
    surfaces = [[row["width"], row["height"]] for row in browser]
    if any(type(v) is not int or not 1 <= v <= 16384 for extent in surfaces for v in extent):
        raise ValueError("invalid drawing surface")
    fields = contract.get("coordinates", [])
    if (not isinstance(fields, list) or not set(fields) <= set(contract["ranges"])
            or set(fields) & {contract["frame"], contract["tick"]}):
        raise ValueError("coordinate tolerance requires registered non-clock range fields")
    abi = contract.get("native")
    if not args.adapter and abi not in ("launch.v1", "pointer.v1"):
        raise ValueError("supply an explicit trusted native adapter")
    portable.build(folder, config, tmp / "linux", native=True)
    library = tmp / "linux" / ("lib" + config["module"] + ".so")
    driver = args.adapter.resolve(strict=True) if args.adapter else Path(__file__).with_name("replay_host.py")
    command = [driver] if args.adapter else [sys.executable, "-I", driver]
    payload = dict(abi=abi, library=str(library), commands=commands, surfaces=surfaces)
    if args.pixels:
        if args.adapter or args.pixels.exists() or "capture" not in report:
            raise ValueError("pixels require a built-in driver, captured assertion and new directory")
        payload["capture"] = str(tmp / "failure.bin")
    result = dict(project=config["name"], contract=contract, inputs=commands,
                  browser=dict(version=report["browser"], renderer=proof["renderer"],
                               files=report["files"], failure=expected, rows=browser),
                  native=dict(platform=platform.platform(),
                              build=hashlib.sha256(library.read_bytes()).hexdigest(),
                              driver=hashlib.sha256(driver.read_bytes()).hexdigest()),
                  absolute_tolerance=args.atol, reproduced=False)
    try:
        raw = subprocess.check_output(command, input=adapters.canonical(payload).encode(),
                                      timeout=20, cwd=folder)
        rows = json.loads(raw)
        adapters.canonical(rows)
        observed = failure(contract, commands, rows)
        result["native"].update(rows=rows, failure=observed)
        diff = mismatch(browser, rows, fields, args.atol)
        result["difference"] = diff
        # A tolerated observation can still cross an assertion threshold.
        result["reproduced"] = (not diff and observed is not None and
                                all(expected[k] == observed[k] for k in ("kind", "stream", "index")))
    except subprocess.TimeoutExpired:
        result["native"]["failure"] = dict(kind="timeout")
    except subprocess.CalledProcessError as error:
        result["native"]["failure"] = dict(kind="exit", code=error.returncode)
    except (ValueError, TypeError, KeyError) as error:
        result["native"]["failure"] = dict(kind="protocol", message=str(error))
    if args.pixels and "rows" in result["native"]:
        import failure_pixels
        result["pixels"] = failure_pixels.compare(args, folder, tmp, report, expected, result)
        result["reproduced"] &= result["pixels"]["accepted"]
    with args.output.open("x") as file:
        file.write(adapters.canonical(result) + "\n")
    print(adapters.canonical(dict(reproduced=result["reproduced"], difference=result.get("difference"),
                                  assertion=result["native"]["failure"],
                                  pixel_match=result.get("pixels", {}).get("exact"),
                                  raster_accepted=result.get("pixels", {}).get("accepted"), output=str(args.output))))
    return int(not result["reproduced"])
