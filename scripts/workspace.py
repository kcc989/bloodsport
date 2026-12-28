"""Print a deterministic development workspace from first-level manifests."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
roots = ("backends", "examples", "extras", "packages", "tools")
# gfx-native and gfx-window need the bgpu packages, which their programs add in their own workspaces.
members = [p.parent.relative_to(root).as_posix()
           for base in roots for p in (root / base).glob("*/package.blood") if p.parent.name not in ("gfx-native", "gfx-window")]
members.extend(["examples/platform-only/replay", "tools/cli/app", "tools/cli/dispatch",
                "packages/physics/character", "packages/physics/rig", "packages/physics/sensing", "vendor/blood/pkg/audio"])
print('Workspace {\n    toolchain: "0.0.25"\n    members: [')
for path in sorted(members):
    print(f'        "{path}",')
print('    ]\n}')
