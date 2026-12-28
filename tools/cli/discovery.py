"""Query the selected Blood workspace and describe local wire contracts."""
import json
import re
import subprocess

import adapters
import projects


def query(root, *args):
    return json.loads(subprocess.check_output(["blood", "--json", *args], cwd=root, text=True))


def packages(root):
    tree = query(root, "map", "--limit", "10000")
    if tree["skipped"]:
        raise ValueError("workspace inventory truncated by Blood")
    found = {}
    for module in tree["modules"]:
        directory = (root / module["name"]).resolve()
        directory.relative_to(root)
        while not (directory / "package.blood").is_file() and directory != root:
            directory = directory.parent
        manifest = directory / "package.blood"
        if directory in found:
            continue
        # Blood 0.0.25 has no pkg list. Only use the manifest as a candidate
        # name source, and verify workspace membership and path with pkg info.
        candidate = re.search(r'\bname\s*:\s*"([\w.-]+)"', manifest.read_text())
        if not candidate:
            raise ValueError(f"cannot identify {manifest}")
        info = query(root, "pkg", "info", candidate[1])
        if (info["source"]["kind"] != "workspace"
                or (root / info["source"]["path"]).resolve() != directory):
            raise ValueError(f"package path mismatch in {manifest}")
        found[directory] = info
    return sorted(found.values(), key=lambda item: item["name"])


def examples(root, inventory, package):
    result = []
    for item in inventory:
        path = item["source"]["path"]
        if not path.startswith("examples/") or package and package not in item["deps"]:
            continue
        example = dict(name=item["name"], path=path, entry=item.get("entry"), deps=item["deps"])
        if (root / path / "README.md").is_file():
            example["guide"] = path + "/README.md"
        result.append(example)
    return result


def search(root, args):
    if args.symbol or (args.examples and args.search is not None) or not 1 <= args.limit <= 200:
        raise ValueError("select one search mode and a limit of 1..200")
    inventory = packages(root)
    if args.package and not any(item["name"] == args.package for item in inventory):
        raise ValueError("unknown workspace package")
    if args.examples:
        return dict(examples=examples(root, inventory, args.package))
    needle = args.search.strip().casefold()
    if not needle:
        raise ValueError("expected nonempty search text")
    data = query(root, "map", "--sig", "--docs", "--limit", "10000")
    if data["skipped"]:
        raise ValueError("signature inventory truncated by Blood")
    paths = {item["source"]["path"]: item["name"] for item in inventory}
    hits = []
    for entry in data["sigs"]:
        if entry["visibility"] != "pub":
            continue
        name = entry["name"].casefold()
        text = (entry["sig"] + " " + (entry.get("doc") or "")).casefold()
        if needle not in name and needle not in text:
            continue
        module = entry["module"]
        while module not in paths and "/" in module:
            module = module.rsplit("/", 1)[0]
        package = paths.get(module)
        if not package or args.package and package != args.package:
            continue
        hits.append(dict(package=package, name=entry["name"], signature=entry["sig"],
                         file=entry["file"], doc=entry.get("doc")))
    hits.sort(key=lambda s: (needle != s["name"].casefold(), needle not in s["name"].casefold(), s["name"]))
    selected = hits[:args.limit]
    matched = {s["package"] for s in selected}
    users = [e for e in examples(root, inventory, None) if matched.intersection(e["deps"])]
    return dict(total=len(hits), symbols=selected, examples=users)


def api(args):
    root = args.workspace.resolve(strict=True)
    if not (root / "workspace.blood").is_file():
        raise ValueError("expected a Blood workspace root")
    if args.examples or args.search is not None:
        return search(root, args)
    if not args.package:
        if args.symbol:
            raise ValueError("use --symbol with --package")
        return dict(packages=packages(root))
    if not re.fullmatch(r"[\w][\w.-]*", args.package):
        raise ValueError("invalid package name")
    info = query(root, "pkg", "info", args.package)
    if info["source"]["kind"] != "workspace":
        raise ValueError("expected a local workspace package")
    path = info["source"]["path"]
    (root / path).resolve().relative_to(root)
    result = query(root, "map", "./" + path, "--sig", "--docs", "--limit", "10000")
    if result["skipped"]:
        raise ValueError("signature inventory truncated by Blood")
    symbols = [s for s in result["sigs"] if s["visibility"] == "pub"
               and (not args.symbol or s["name"] == args.symbol)]
    if args.symbol and not symbols:
        raise ValueError(f"no public symbol {args.symbol} in {args.package}")
    return dict(package=info, symbols=symbols)


def obj(**props):
    return dict(type="object", properties=props, required=list(props))


def number(lo, hi):
    return dict(type="integer", minimum=lo, maximum=hi)


def array(item, maximum, minimum=0):
    return dict(type="array", items=item, minItems=minimum, maxItems=maximum)


STRING = dict(type="string", minLength=1)
U64 = number(0, 2**64-1)
HASH = dict(obj(lo=U64, hi=U64), additionalProperties=False)
SNAPSHOT = obj(schema=STRING, payload=dict(STRING, contentMediaType="application/json"))
REQUEST = obj(start=number(0, 99999), previous=HASH, snapshot=dict(anyOf=[SNAPSHOT, dict(type="null")]),
              commands=array(dict(STRING, contentMediaType="application/json"), 100000, 1))
ROW = obj(tick=number(0, 99999), stream=STRING, kind=dict(enum=["counter", "span", "event"]),
          value={})
TICK = obj(tick=number(0, 99999), input_hash=HASH, state_hash=HASH, snapshot=SNAPSHOT,
           streams=dict(type="array", items=ROW))
TRACE = obj(format=dict(const=adapters.FORMAT), example=STRING, initial=HASH,
            inputs=array({}, 100000, 1), ticks=array(TICK, 100000, 1))
COMMAND = dict(obj(steps=number(1, 8)), additionalProperties=False)
COMMAND["properties"].update(key=dict(const="Space"), click=dict(type="boolean"),
                             move=dict(type="array", prefixItems=[number(0, 639), number(0, 399)],
                                       minItems=2, maxItems=2), content={}, input={})
ASSERTION = dict(oneOf=[
    dict(obj(tick=number(0, 99999), stream=STRING, values=dict(type="array")), additionalProperties=False),
    dict(obj(tick=number(0, 99999), stream=STRING, within=array(dict(type="number"), 2, 2)),
         additionalProperties=False)])
SCHEMAS = {"play-assertions": dict(type="array", items=ASSERTION, minItems=1),
           "request": REQUEST, "trace": TRACE, "browser-inputs": array(COMMAND, 128, 1)}


def schema(args):
    schemas = dict(SCHEMAS)
    if args.project:
        config = projects.registration(args.project)
        if "reload" in config:
            rule = config["reload"]
            props = {key: dict(type=kind) for key, kind in rule["fields"].items()}
            for key, (lo, hi) in rule.get("bounds", {}).items():
                props[key].update(minimum=lo, maximum=hi)
            schemas["content"] = obj(schema=dict(const=rule["schema"]),
                                     snapshot=dict(const=rule["snapshot"]),
                                     fields=dict(obj(**props), additionalProperties=False))
            if "inspector" in config:
                revision = number(0, 2**53 - 1)
                patch = dict(type="object", minProperties=1, additionalProperties=False,
                             properties={k: props[k] for k in config["inspector"]["tunables"]})
                operations = [obj(op=dict(const="get")),
                              obj(op=dict(const="set"), revision=revision, fields=patch)]
                if config["inspector"].get("reload") is True:
                    operations.append(obj(op=dict(const="reload"), revision=revision))
                schemas["inspector"] = dict(oneOf=[dict(op, additionalProperties=False)
                                                    for op in operations])
        if "input_schema" in config:
            schemas["inputs"] = array(config["input_schema"], config.get("max_inputs", 100000), 1)
        if "explorer" in config:
            command = dict(COMMAND, properties=dict(COMMAND["properties"]))
            if "content" in schemas:
                command["properties"]["content"] = schemas["content"]
            schemas["inputs"] = array(command, 128, 1)
        if "trace_schema" in config:
            contract = config["trace_schema"]
            streams = [obj(stream=dict(const=key), kind=dict(const=rule["kind"]),
                           value=dict(type=rule["type"]), tick=number(0, 99999))
                       for key, rule in contract["streams"].items()]
            schemas["observation"] = dict(oneOf=streams)
    if not args.name:
        return dict(schemas=sorted(schemas))
    if args.name not in schemas:
        raise ValueError("schema unavailable for this registration")
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", **schemas[args.name]}
