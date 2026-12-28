"""Publish and inspect fixed-name, pinned public reports without importing an app."""
from dataclasses import dataclass
import hashlib
import json
import re

from .actions import require
from .observations import Observer, canonical

FORMAT = "bloodsport.timeline.1"
MAX_ROWS = 32
SHA = re.compile(r"[0-9a-f]{64}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(report):
    observer = Observer(report["schema"],report["fields"],rate=report["rate_hz"],
                        ticks=report["ticks"],rgb=tuple(report["rgb"]) if report["rgb"] is not None else None)
    rows = report["rows"]
    require(type(rows) is list and 1<=len(rows)<=256, "invalid observation count")
    for row in rows:
        observer._append(row["tick"],row["values"],row.get("rgb_sha256"))
    observer.verify(report, report["actions_sha256"])


def encode(report, host, sources, compiler):
    require(host in ("native","browser") and SHA.fullmatch(sources) and type(compiler) is str and compiler,
            "invalid timeline provenance")
    validate(report)
    data = (json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()
    require(len(data)<=512*1024,"timeline exceeds size limit")
    receipt = dict(format=FORMAT, host=host, sources_sha256=sources,
                   compiler_sha256=digest(compiler.encode()), observations_sha256=digest(data))
    return {"timeline.json":(canonical(receipt)+"\n").encode(), "observations.json":data}


def read(root, name, limit):
    path = root/name
    require(not path.is_symlink() and path.is_file(), "expected a local timeline file")
    with path.open("rb") as stream:
        data = stream.read(limit+1)
    require(len(data)<=limit,"timeline exceeds size limit")
    return data


def unique(pairs):
    data = dict(pairs)
    require(len(data)==len(pairs),"duplicate timeline key")
    return data


@dataclass(repr=False)
class Selection:
    public: dict
    schema: str
    tape: str
    limit: int
    size: list | None
    frames: tuple | None


def load(root, pin, fields):
    return select(root,pin,fields).public


def select(root, pin, fields, *, frames=False):
    """Keep comparison metadata separate from the public inspection projection."""
    try:
        require(root.absolute()==root.resolve(strict=True) and SHA.fullmatch(pin), "invalid timeline pin or path")
        raw = read(root,"timeline.json",1024)
        require(digest(raw)==pin, "timeline receipt mismatch")
        meta = json.loads(raw,object_pairs_hook=unique)
        keys = {"observations_sha256","sources_sha256","compiler_sha256"}
        require(meta.keys()==keys|{"host","format"} and meta["format"]==FORMAT
                and meta["host"] in ("native","browser")
                and all(SHA.fullmatch(meta[k]) for k in keys), "invalid timeline provenance")
        data = read(root,"observations.json",512*1024)
        require(digest(data)==meta["observations_sha256"], "observation digest mismatch")
        report = json.loads(data,object_pairs_hook=unique)
        validate(report)
        rows = report["rows"]
    except (AttributeError,KeyError,TypeError,RecursionError,OverflowError,OSError,ValueError,RuntimeError):
        raise ValueError("invalid timeline, receipt or provenance") from None
    require(fields and len(fields)<=16 and set(fields)<=report["fields"].keys(),
            "select explicitly registered observation fields")
    public = dict(receipt_sha256=pin, sources_sha256=meta["sources_sha256"],
                compiler_sha256=meta["compiler_sha256"], host=meta["host"], rate_hz=report["rate_hz"],
                total=len(rows), fields={k:report["fields"][k] for k in sorted(fields)},
                rows=[dict(tick=r["tick"],end_ns=r["end_ns"],values={k:r["values"][k] for k in fields})
                      for r in rows])
    if frames:
        require(report["rgb"] is not None, "no recorded frame digests")
    return Selection(public, report["schema"], report["actions_sha256"], report["ticks"],
                     report["rgb"] if frames else None, tuple(r["rgb_sha256"] for r in rows) if frames else None)


def window(data, start, count, stream=None):
    require(type(start) is int and type(count) is int and 0<=start<data["total"]
            and 1<=count<=MAX_ROWS, "select a valid window of 1..32 steps")
    page = dict(data,rows=data["rows"][start:start+count])
    if stream is not None:
        require(stream in data["fields"], "unregistered field")
        page["fields"] = {stream:data["fields"][stream]}
        page["rows"] = [dict(tick=row["tick"],end_ns=row["end_ns"],value=row["values"][stream])
                        for row in page["rows"]]
    return page


def compare(left, right, fields, start, count, frames=False):
    """Compare only the requested interval and authorized data, in tick then field order."""
    a,b = left.public,right.public
    require(type(start) is int and type(count) is int and start>=0 and 1<=count<=MAX_ROWS
            and start+count<=256, "select a valid window of 1..32 steps")
    require(type(fields) is list and 1<=len(fields)<=16 and all(type(k) is str for k in fields)
            and len(fields)==len(set(fields)) and set(fields)<=a["fields"].keys() & b["fields"].keys(),
            "select distinct fields registered for both timelines")
    require(not frames or (left.frames is not None and right.frames is not None),
            "frame comparison requires approval for both timelines")

    def origin(data):
        return {k:data[k] for k in ("receipt_sha256","host","sources_sha256","compiler_sha256","total","rate_hz")}

    report = dict(baseline=origin(a),candidate=origin(b),fields=fields,frames=frames,start=start,count=count)
    errors = []
    if left.schema!=right.schema or any(a["fields"][k]!=b["fields"][k] for k in fields):
        errors.append("schema")
    if left.limit!=right.limit or a["rate_hz"]!=b["rate_hz"]:
        errors.append("clock")
    if left.tape!=right.tape:
        errors.append("action_tape")
    if frames and left.size!=right.size:
        errors.append("frame_size")
    if errors:
        return dict(report,status="incompatible",reasons=errors)
    if start+count>min(a["total"],b["total"]):
        return dict(report,status="incomplete")

    scalar = pixel = first = None
    for i in range(start,start+count):
        before,after = a["rows"][i],b["rows"][i]
        if scalar is None:
            for field in fields:
                old,new = before["values"][field],after["values"][field]
                if canonical(old)!=canonical(new):
                    scalar = dict(tick=i,field=field,before=old,after=new)
                    break
        if frames and pixel is None and left.frames[i]!=right.frames[i]:
            pixel = i
        if first is None and (scalar is not None or pixel is not None):
            first = i
    return dict(report,status="match" if first is None else "different",
                first_tick=first,first_field=scalar,first_frame_tick=pixel)
