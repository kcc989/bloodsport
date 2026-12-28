"""Resolve Blood workspace dependencies and flag accidental framework dependencies."""
import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def index(packages):
    result = {}
    for package in packages:
        name = package["name"]
        if package["source"]["kind"] != "workspace" or name in result:
            raise ValueError(f"expected one local definition of {name}")
        result[name] = {key: package[key] for key in ("version", "deps", "caps", "allow_ffi")}
        result[name]["path"] = package["source"]["path"]
    return result


def resolve(graph, roots):
    found = set()
    active = set()

    def visit(name):
        if name in active:
            raise ValueError(f"dependency cycle through {name}")
        if name not in graph:
            raise ValueError(f"unavailable package {name}")
        if name in found:
            return
        active.add(name)
        for dep in graph[name]["deps"]:
            visit(dep)
        active.remove(name)
        found.add(name)

    for root in roots:
        visit(root)
    return {key: graph[key] for key in sorted(found)}


def check(graph):
    for name, package in graph.items():
        closure = resolve(graph, [name])
        if package["path"].startswith(("packages/", "backends/", "vendor/")):
            for dep, info in closure.items():
                # The explicitly selected sensing integration combines physics
                # and action windows. Any core consumer of it still fails here
                # when the consumer's own transitive closure reaches bs_action.
                if (name == "sensing" and package["path"] == "packages/physics/sensing"
                        and dep == "bs_action" and info["path"] == "extras/action"):
                    continue
                if info["path"].startswith(("examples/", "extras/", "tools/")):
                    raise ValueError(f"{name} requires optional component {dep}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="roots to resolve (default all)")
    args = parser.parse_args()
    inventory = subprocess.check_output([ROOT / "tools/cli/bloodsport", "api"], cwd=ROOT)
    graph = index(json.loads(inventory)["packages"])
    check(graph)
    print(json.dumps(resolve(graph, args.names or graph), sort_keys=True, indent=2))
