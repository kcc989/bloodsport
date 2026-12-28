"""Measure a disposable graphics starter through the public build and live CLI."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import select
import subprocess
import tempfile
import time

root = Path(__file__).resolve().parents[2]
cli = root / "tools/cli/bloodsport"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def measure(folder):
    # Separate compiler caches from the checkout without deleting user data.
    env = dict(os.environ, XDG_CACHE_HOME=str(folder / "cache"))
    app = folder / "graphics"
    subprocess.run([cli, "new", app, "--template", "graphics"], check=True, env=env,
                   stdout=subprocess.DEVNULL, timeout=60)
    source = app / "app/lib.blood"
    original = source.read_text()
    require(original.count("* 0.36") == 1, "starter geometry changed")
    builds = {}
    for stage in ("cold", "unchanged", "edited"):
        if stage == "edited":
            source.write_text(original.replace("* 0.36", "* 0.32"))
        destination = folder / stage
        start = time.monotonic_ns()
        subprocess.run([cli, "build", "--project", app, "--output", destination],
                       check=True, env=env, stdout=subprocess.DEVNULL, timeout=180)
        elapsed = time.monotonic_ns() - start
        builds[stage] = dict(ms=elapsed/1e6,
                             sha256=hashlib.sha256((destination / "draw.wasm").read_bytes()).hexdigest())
    require(builds["edited"]["sha256"] != builds["cold"]["sha256"], "edit did not affect WASM")
    path = app / "web/content.json"
    content = json.loads(path.read_text())
    rows = []
    with subprocess.Popen([cli, "live", "--project", app, "--allow-reload"], env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        def receive(limit):
            require(select.select([proc.stdout], [], [], limit)[0], "inspector timed out")
            return json.loads(proc.stdout.readline())

        try:
            ready = receive(180)
            require(ready["ready"] and ready["reload"], "inspector failed to initialize")
            state = ready["state"]
            require(abs(state["observations"]["radius"] - 128) < .01, "edited starter not active")
            for index in range(20):
                scale = .5 if index % 2 == 0 else 1
                content["fields"]["scale"] = scale
                start = time.monotonic_ns()
                path.write_text(json.dumps(content))
                print(json.dumps(dict(op="reload", revision=state["revision"])), file=proc.stdin, flush=True)
                result = receive(15)
                elapsed = time.monotonic_ns() - start
                require(result["ok"], result)
                after = result["state"]
                observation = after["observations"]
                require(after["revision"] == state["revision"] + 1 and after["fields"]["scale"] == scale
                        and observation["frame"] > state["observations"]["frame"]
                        and abs(observation["radius"] - 128*scale) < .01, "reload not observed")
                rows.append(dict(ms=elapsed/1e6, revision=after["revision"], frame=observation["frame"],
                                 radius=observation["radius"]))
                state = after
            proc.stdin.close()
            require(proc.wait(timeout=20) == 0, "inspector shutdown failed")
        finally:
            if proc.poll() is None:
                proc.kill()
    times = sorted(row["ms"] for row in rows)
    return dict(revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
                platform=platform.platform(), builds=builds, reloads=rows,
                p95_ms=times[math.ceil(.95*len(rows))-1], max_ms=max(times))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    require(not args.report.exists(), "use a new report path")
    with tempfile.TemporaryDirectory() as tmp:
        result = measure(Path(tmp))
    with args.report.open("x") as out:
        json.dump(result, out, indent=2)
        out.write("\n")
    print("Builds", result["builds"], "Reload p95 ms", result["p95_ms"], "max", result["max_ms"])
