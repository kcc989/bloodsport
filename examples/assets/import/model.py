"""Inventory or test a local GLB against the installed Blood skin bundle cooker."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
from subprocess import run
import sys
from tempfile import TemporaryDirectory

HOME = Path(__file__).resolve().parent
LIMIT = 64 << 20


def index(value, items, label):
    if type(value) is not int or not 0 <= value < len(items):
        raise ValueError(f"invalid {label} index {value!r}")
    return items[value]


def inventory(data):
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("expected binary glTF 2.0 (.glb) with embedded resources")
    version, length, size, kind = struct.unpack_from("<III4s", data, 4)
    if version != 2 or length != len(data) or size > length-20 or kind != b"JSON":
        raise ValueError("invalid GLB 2 header")
    doc = json.loads(data[20:20+size])
    if doc["asset"]["version"] != "2.0":
        raise ValueError("expected glTF 2.0")
    parts = []
    for i, node in enumerate(doc.get("nodes", [])):
        if "mesh" not in node:
            continue
        mesh = index(node["mesh"], doc["meshes"], "mesh")
        for j, primitive in enumerate(mesh["primitives"]):
            material = primitive.get("material")
            m = {} if material is None else index(material, doc["materials"], "material")
            slots = {}
            for obj in (m, m.get("pbrMetallicRoughness", {})):
                for name in ("baseColorTexture", "normalTexture", "metallicRoughnessTexture",
                             "occlusionTexture", "emissiveTexture"):
                    if name in obj:
                        ref = obj[name]
                        tex = index(ref["index"], doc["textures"], "texture")
                        sampler = index(tex["sampler"], doc["samplers"], "sampler") if "sampler" in tex else {}
                        slots[name] = dict(texture=ref["index"], uv=ref.get("texCoord", 0), sampler=sampler,
                                           transform=ref.get("extensions", {}).get("KHR_texture_transform"))
            parts.append(dict(id=f"{i}:{j}", node=i, name=node.get("name"), mesh=node["mesh"],
                              mesh_name=mesh.get("name"), skin=node.get("skin"), part=j,
                              targets=len(primitive.get("targets", [])), material=material,
                              material_name=m.get("name"), alpha=m.get("alphaMode", "OPAQUE"),
                              attributes=sorted(primitive["attributes"]), maps=slots))
    clips = [dict(id=i, name=clip.get("name"), channels=len(clip["channels"]))
             for i, clip in enumerate(doc.get("animations", []))]
    return dict(schema=1, profile="skin-bundle-3", source_sha256=sha256(data).hexdigest(),
                required=doc.get("extensionsRequired", []), used=doc.get("extensionsUsed", []),
                clips=clips, parts=parts, status="inventory")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n", encoding="utf8")


def probe(part, work, output, report):
    if part["skin"] is None:
        raise ValueError("unskinned primitive outside skin bundle profile")
    request = dict(node=part["node"], part=part["part"], clip=report["clip"], bundle=True,
                   morph=bool(part["targets"]), budget=LIMIT, white_limit=report["white_limit"])
    write_json(work/"request.json", request)
    result = run([HOME/"cook"], cwd=work, capture_output=True, text=True)
    if result.returncode:
        detail = result.stdout.strip()
        if not detail.startswith("Import rejected:"):
            raise RuntimeError(result.stderr.strip() or "cooker failed")
        raise ValueError(detail)
    info = json.loads((work/"material.json").read_bytes())
    folder = f'parts/{part["node"]}-{part["part"]}'
    root = output/folder
    root.mkdir(parents=True)
    for filename in ["manifest.json", "material.json", "mesh.bmas", "clip.bmas"] + (
            ["morph.bmas"] if info["morph_bytes"] else []):
        (work/filename).rename(root/filename)
    images = {}
    for slot, desc in ([("base", info)] if info["image_bytes"] else []) + [
            (m["slot"], m) for m in info["maps"]]:
        raw = (work/(slot+".image")).read_bytes()
        key = sha256(raw).hexdigest()
        if key != desc["image_sha256"] or len(raw) != desc["image_bytes"]:
            raise RuntimeError("image dependency changed")
        stem = "textures/"+key
        images[slot] = stem
        if not (output/(stem+".json")).exists():
            from cook_texture import cook
            artifact, meta = cook(raw)
            (output/(stem+".bmas")).write_bytes(artifact)
            (output/(stem+".json")).write_bytes(meta)
    part.update(status="supported", folder=folder, textures=images, white_error=info["white_error"],
                morph_bytes=info["morph_bytes"])


def inspect(args):
    if not args.source.is_file() or args.source.stat().st_size > LIMIT:
        raise ValueError("expected a local GLB up to 64 MiB")
    data = args.source.read_bytes()
    report = inventory(data)
    if args.clip is None:
        if args.export or args.select:
            raise ValueError("specify --clip INDEX or --clip rest to check selections")
        return report
    clip = None if args.clip == "rest" else int(args.clip)
    if clip is not None:
        index(clip, report["clips"], "animation")
    if not 0 <= args.white_limit <= 1:
        raise ValueError("white limit must be in [0,1]")
    selected = set(args.select or (p["id"] for p in report["parts"]))
    if not selected or selected.difference(p["id"] for p in report["parts"]):
        raise ValueError("missing or unknown node:part selection")
    if len(selected) > 256:
        raise ValueError("select at most 256 primitives per invocation")
    if args.export and (args.export.exists() or args.export.is_symlink()):
        raise ValueError("export destination already exists")
    report.update(status="supported", clip=clip, white_limit=args.white_limit)
    with TemporaryDirectory(dir=args.export.parent if args.export else None) as stage:
        work = Path(stage)
        (work/"source.glb").write_bytes(data)
        output = work/"model"
        (output/"textures").mkdir(parents=True)
        for part in report["parts"]:
            if part["id"] not in selected:
                part["status"] = "unselected"
                continue
            try:
                probe(part, work, output, report)
            except (ValueError, OSError) as error:
                if isinstance(error, OSError) and error.errno is not None:
                    raise
                part.update(status="unsupported", reason=str(error))
                report["status"] = "unsupported"
        if args.export and report["status"] == "supported":
            write_json(output/"report.json", report)
            output.rename(args.export)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="local binary glTF 2.0 file")
    parser.add_argument("--clip", help="probe an animation index or rest, omit for inventory only")
    parser.add_argument("--select", action="append", metavar="NODE:PART", help="repeat to select a subset")
    parser.add_argument("--white-limit", type=float, default=0, help="allowed linear RGB tint error")
    parser.add_argument("--export", type=Path, help="publish all selected parts into a new directory")
    args = parser.parse_args()
    sys.path.insert(0, str(HOME/"sdk/packages/assets"))
    try:
        report = inspect(args)
        print(json.dumps(report, indent=2, allow_nan=False))
        return 1 if report["status"] == "unsupported" else 0
    except (OSError, ValueError, TypeError, IndexError, KeyError, AttributeError, RuntimeError,
            ImportError, RecursionError) as error:
        print(json.dumps(dict(status="error", reason=str(error))))
        return 2


if __name__ == "__main__":
    sys.exit(main())
