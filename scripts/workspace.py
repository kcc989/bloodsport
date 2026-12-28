"""Print a deterministic development workspace from first-level manifests."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
roots = ("backends", "examples", "extras", "packages", "tools")
members = [p.parent.relative_to(root).as_posix()
           for base in roots for p in (root / base).glob("*/package.blood")]
members.extend(["examples/platform-only/replay", "tools/cli/app", "tools/cli/dispatch", "vendor/blood/pkg/audio"])
print('Workspace {\n    toolchain: "0.0.25"\n    members: [')
for path in sorted(members):
    print(f'        "{path}",')
print('    ]\n}')
