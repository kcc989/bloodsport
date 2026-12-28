#!/usr/bin/env python3
"""Plot dispatch's pending work with the native draw fixture, then verify replay."""
import argparse
import json
import subprocess
from pathlib import Path

CLI = Path(__file__).resolve().with_name("bloodsport")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    folder = args.output
    folder.mkdir(parents=True)
    trace = folder / "dispatch.json"
    positions = folder / "positions.json"
    frames = folder / "frames"
    repeat = folder / "replayed"
    # This application chooses its own scale and subscribes only to a counter.
    points = []
    with subprocess.Popen([CLI, "run", "--example", "dispatch", "--live", "queue.pending",
                           "--record", trace], stdout=subprocess.PIPE, text=True) as process:
        for line in process.stdout:
            event = json.loads(line)
            points.append([160 + event["tick"] * 100, 250 - event["value"] * 50])
            print(f"tick {event['tick']} pending {event['value']}", flush=True)
        if process.wait():
            raise SystemExit("dispatch failed")
    positions.write_text(json.dumps(points))
    subprocess.run([CLI, "capture", "--inputs", positions, "--output", frames], check=True)
    subprocess.run([CLI, "replay", trace], check=True)
    subprocess.run([CLI, "capture", "--inputs", frames / "manifest.json",
                    "--output", repeat], check=True)
    subprocess.run([CLI, "compare", frames, repeat], check=True)


if __name__ == "__main__":
    main()
