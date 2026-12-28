"""Check the reuse index and pins without fetching external dependencies."""
import hashlib
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
manifest = json.loads((root / "docs/reuse.json").read_text())
lock = dict(line.split("=", 1) for line in (root / manifest["bloodshot"]["lock"]).read_text().splitlines())
pins = {lock["source"].removesuffix(".git"): lock["revision"],
        manifest["blood"]["source"]: manifest["blood"]["revision"]}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def verify_pins(data, record):
    if isinstance(data, list):
        for item in data:
            verify_pins(item, record)
    elif isinstance(data, dict):
        for key in ("source", "upstream", "url"):
            url = data.get(key)
            if isinstance(url, str) and url in pins:
                require(data.get("revision", data.get("commit")) == pins[url],
                        f"Review upstream revision in {record}")
        for item in data.values():
            verify_pins(item, record)


tracked = set(subprocess.check_output(["git", "ls-files"], cwd=root, text=True).splitlines())
expected = {"/".join(path.split("/")[:2]) for path in tracked
            if path.split("/")[0] in {"packages", "examples", "extras", "backends", "tools"}}
indexed = set()
records = set()
for name in ("blood", "bloodshot"):
    records.update(manifest[name]["notices"])
for area in manifest["areas"]:
    for field in ("paths", "method", "records", "benchmark", "limits"):
        require(area.get(field), f"Missing {field} in {area}")
    for path in area["paths"]:
        require(path not in indexed, f"Duplicate area for {path}")
        indexed.add(path)
    records.update(area["records"])
    records.add(area["benchmark"].split()[-1])
    for path in area.get("upstream", []):
        records.add("vendor/bloodshot/" + path)
require(indexed == expected, f"Update docs/reuse.json for {sorted(indexed ^ expected)}")
required = {path for path in tracked if path.endswith("/reuse.json") and path != "docs/reuse.json"}
require(required <= records, f"Unlisted reuse records: {sorted(required - records)}")
for path in sorted(records):
    require(path in tracked and (root / path).is_file(), f"Missing record {path}")
    if path.endswith("/reuse.json"):
        verify_pins(json.loads((root / path).read_text()), path)
for lock_name in ("backends/nav-web/package-lock.json", "backends/physics-rapier/Cargo.lock"):
    checksum = hashlib.sha256((root / lock_name).read_bytes()).hexdigest()
    require(checksum in (root / "docs/DEPENDENCIES.md").read_text(),
            f"Regenerate docs/DEPENDENCIES.md for {lock_name} with scripts/licenses.py")
print(f"Verified reuse records for {len(indexed)} directories")
