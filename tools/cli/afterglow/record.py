"""Record the trusted Afterglow sample's early jump through its own conformance host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys


NATIVE_HOST = "c71ebe37eb7013e8313df42949ba6ceecb7c9e3be17be728d6819d2faebbe835"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, allow_nan=False, indent=2) + "\n")


def observe(dest, tape, landing, schema_id):
    pcm = sha(dest / "impact.f32")
    rows = [dict(x=r[0], height=r[1], grounded=bool(r[3]), ring=r[7],
                 impact_sha256=pcm if landing and i == landing else "")
            for i, r in enumerate(struct.iter_unpack("<12f", (dest / "motion.bin").read_bytes()))]
    if len(rows) != len(tape) or (landing and rows[landing]["ring"] != 1):
        raise ValueError("incomplete studio motion")
    fields = dict(x="number", height="number", grounded="boolean", ring="number", impact_sha256="string")
    schema = dict(id=schema_id, streams={
        k: dict(kind="event", type=v, per_tick=True) for k, v in fields.items()})
    write(dest / "inputs.json", tape)
    write(dest / "record.json", dict(format="bloodsport.observations.1", trace_schema=schema,
                                     inputs=tape, rows=rows))


def record(app, dest):
    # This host initializes 120 zero bytes and presses Space only at 12.
    # Refuse a modified tape instead of labeling it as the early preset.
    if sha(app / "native/capture.blood") != NATIVE_HOST:
        raise ValueError("unrecognized Afterglow input host")
    dest.mkdir(parents=True)
    # check.py asserts the browser arrays equal native motion and PCM and
    # reads back both renderers. Never allow Python to disable those checks.
    env = os.environ.copy()
    env.pop("PYTHONOPTIMIZE", None)
    env.pop("CARGO_TARGET_DIR", None)
    with (dest / "build.log").open("w") as log:
        for script, limit in (("rebuild.py", 720), ("check.py", 180)):
            subprocess.run([sys.executable, script], cwd=app, env=env, check=True,
                           timeout=limit, stdout=log, stderr=subprocess.STDOUT)
    report = json.loads((app / "report.json").read_bytes())
    if report["landing_ticks"] != [44, 84] or (app / "impact.f32").stat().st_size != 4800*8:
        raise ValueError("unexpected studio landing or stereo block")
    for name in ("report.json", "motion.bin", "impact.f32", "impact.wav",
                 "native-1.png", "browser-1.png", "native-2.png", "browser-2.png"):
        shutil.copyfile(app / name, dest / name)
    tape = [dict(space=i == 12) for i in range(120)]
    observe(dest, tape, 44, "afterglow.early.1")
    receipt = dict(build_sha256={f: sha(app / f) for f in (
        "app/motion.blood", "native/capture.blood", "check.py", "web/studio.js", "libtrace.so",
        "web/app.wasm", "web/solver.wasm", "sdk/sdk.lock.json")},
        files_sha256={p.name: sha(p) for p in dest.iterdir() if p.suffix != ".log"})
    write(dest / "receipt.json", receipt)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(record(args.studio.resolve(strict=True), args.output.resolve())))
