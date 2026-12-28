"""Resolve exact names against two pinned local GLBs and export a runtime map."""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate key {key}")
        result[key] = value
    return result


def names(path, digest):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"asset changed {path}")
    end = 20 + struct.unpack_from("<I", data, 12)[0]
    return [n.get("name") for n in json.loads(data[20:end])["nodes"]]


def resolve(nodes, name):
    if not isinstance(name, str) or not name or nodes.count(name) != 1:
        raise ValueError(f"{name!r} has {nodes.count(name)} matches")
    return nodes.index(name)


def compile_map(text, source, target):
    doc = json.loads(text, object_pairs_hook=unique)
    if (not isinstance(doc, dict) or set(doc) !=
            {"schema","source","target","orientation","units","pairs","weights"}
            or type(doc["schema"]) is not int or doc["schema"] != 1):
        raise ValueError("expected correspondence schema 1")
    a, b = names(source, doc["source"]), names(target, doc["target"])
    q = doc["orientation"]
    def number(x):
        return type(x) in (int, float) and abs(x) <= 3.4e38
    if (not isinstance(q, list) or len(q) != 4 or not all(map(number, q))
            or abs(sum(x*x for x in q)-1) > 0.0001
            or not number(doc["units"]) or doc["units"] < 1.18e-38):
        raise ValueError("expected unit xyzw quaternion and positive normal f32 unit scale")
    if not isinstance(doc["pairs"], list) or not doc["pairs"] or not isinstance(doc["weights"], dict):
        raise ValueError("expected pairs and weight map")
    pairs = []
    used_a, used_b = set(), set()
    for entry in doc["pairs"]:
        if not isinstance(entry, list) or len(entry) != 3 or type(entry[2]) is not bool:
            raise ValueError("expected source, target and translation flag")
        i, j = resolve(a, entry[0]), resolve(b, entry[1])
        if i in used_a or j in used_b:
            raise ValueError(f"repeated source or target in {entry}")
        used_a.add(i)
        used_b.add(j)
        pairs.append(dict(source=i, target=j, translate=entry[2]))
    rules = []
    for name, weight in doc.pop("weights").items():
        if not number(weight) or not 0 <= weight <= 1:
            raise ValueError(f"invalid weight for {name}")
        rules.append(dict(row=0, node=resolve(a, name), weight=weight))
    doc.update(pairs=sorted(pairs, key=lambda p:p["target"]), rules=rules)
    for label, nodes, used in [("source",a,used_a),("target",b,used_b)]:
        print("Unmatched", label, [(i,n) for i,n in enumerate(nodes) if i not in used], file=sys.stderr)
    return json.dumps(doc, allow_nan=False, separators=(",",":"))


if __name__ == "__main__":
    authored, source, target = sys.argv[1:]
    print(compile_map(Path(authored).read_text(), source, target))
