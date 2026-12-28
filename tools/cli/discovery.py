"""Describe the packages of the selected Blood workspace for agents."""
import json
import subprocess

import diagnostics
import projects


def query(root, *args):
    return json.loads(subprocess.check_output(["blood", "--json", *args], cwd=root, text=True))


def moved(root, *args):
    """Ask the Blood program, which owns every api query except the guide."""
    run = subprocess.run([diagnostics.CLI, "api", "--workspace", root, *args], capture_output=True, text=True)
    if run.returncode:
        raise ValueError(run.stderr.strip().removeprefix("bloodsport: "))
    return json.loads(run.stdout)


def signatures(root, inventory):
    data = query(root, "map", "--sig", "--docs", "--limit", "10000")
    if data["skipped"]:
        raise ValueError("signature inventory truncated by Blood")
    paths = {item["source"]["path"]: item["name"] for item in inventory}
    for entry in data["sigs"]:
        if entry["visibility"] != "pub":
            continue
        module = entry["module"]
        while module not in paths and "/" in module:
            module = module.rsplit("/", 1)[0]
        if module in paths:
            yield paths[module], entry


def host_matrix():
    # Use the published validation table. It describes the checkout, never a probe.
    path = "docs/VALIDATION.md"
    section = (projects.ROOT / path).read_text().split("## Platform compatibility\n", 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        if not line.startswith("| "):
            continue
        host, tested, repeat, limit = (item.strip() for item in line.strip("|").split("|"))
        if host not in ("Host", "---"):
            rows.append(dict(host=host, exercised=tested, repeat=repeat, limit=limit))
    if not rows:
        raise ValueError("empty platform compatibility table")
    return dict(source=path + "#platform-compatibility", local_probe=False, rows=rows)


def guide(args):
    import kit
    root = args.workspace.resolve(strict=True)
    if args.examples or args.search is not None or not 1 <= args.limit <= 200:
        raise ValueError("use --guide with optional --package, --symbol and --limit 1..200")
    if args.symbol and not args.package:
        raise ValueError("use --symbol with --package")
    inventory = moved(root)["packages"]
    users = moved(root, "--examples")["examples"]
    graph = kit.sdk.index(inventory)
    grouped = {p["name"]: [] for p in inventory}
    for name, entry in signatures(root, inventory):
        if not args.symbol or entry["name"] == args.symbol:
            grouped[name].append({k: entry[k] for k in ("name", "kind", "sig", "file")})
    rows = []
    for item in inventory:
        name = item["name"]
        path = item["source"]["path"]
        flags = kit.options(name)
        if args.package and name != args.package:
            continue
        if not args.package and root == projects.ROOT and flags is None:
            continue
        symbols = sorted(grouped[name], key=lambda s: (s["kind"] != "fn", s["name"], s["file"]))
        if args.symbol and not symbols:
            raise ValueError(f"no public symbol {args.symbol} in {name}")
        checks = [["blood", "check", "./" + path]]
        listing = subprocess.run(["blood", "--json", "test", "./" + path, "--list"],
                                 cwd=root, capture_output=True, text=True)
        listed = None
        if listing.stdout:
            result = json.loads(listing.stdout)
            if listing.returncode == 0 and result.get("ok"):
                listed = result["listed"]
            elif result.get("refusals") == [{"name": "", "why": "no matching tests"}]:
                listed = 0
        try:
            closure = kit.sdk.resolve(graph, [name])
            ffi = [dep for dep, details in closure.items() if details["allow_ffi"]]
        except ValueError:
            ffi = None  # External dependencies can be absent from a workspace map.
        if listed:
            checks.append(["blood", "test", "./" + path, "--list"])
            if ffi == []:
                checks.append(["blood", "test", "./" + path])
        row = dict(package=name, path=path, deps=item["deps"], caps=item["caps"],
                   allow_ffi=item["allow_ffi"], ffi_packages=ffi, listed_tests=listed,
                   checks=checks, matches=len(symbols),
                   symbols=symbols[:args.limit if args.package else 1],
                   examples=[user for user in users if name in user["deps"]])
        if (root / path / "README.md").is_file():
            row["guide"] = path + "/README.md"
        if root == projects.ROOT and flags is not None:
            row["pack_flags"] = flags
            if name == "gfx":
                row["host_adapters"] = sorted(kit.sdk.GFX_ADAPTERS)
        rows.append(row)
    if args.package and not rows:
        raise ValueError("unknown workspace package")
    result = dict(compiler=subprocess.check_output(["blood", "--version"], cwd=root, text=True).strip(),
                  packages=rows, host_matrix=host_matrix())
    if root == projects.ROOT:
        from recording.capabilities import inventory as recorder_inventory
        result["recorder"] = recorder_inventory()
        result["kit_only"] = [dict(package=name, pack_flags=kit.options(name))
                              for name in sorted((kit.sdk.HOST_PACKAGES.keys() | kit.sdk.COMBINED.keys())
                                                 - grouped.keys())]
    return result
