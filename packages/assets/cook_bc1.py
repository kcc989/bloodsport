"""Optional offline opaque color adapter. Pillow writes DDS, only blocks ship."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image


def cook(index, level, rgba):
    if len(index)>4096:
        raise ValueError("Oversize mip index")
    m = json.loads(index)
    w,h = m["width"],m["height"]
    if (m["schema"]!=1 or not 0<w<=8192 or not 0<h<=8192
            or w*h>16777216 or not 0<=level<max(w,h).bit_length()
            or len(m["hashes"])!=max(w,h).bit_length()):
        raise ValueError("Invalid mip index or level")
    w,h = max(1,w>>level),max(1,h>>level)
    digest = sha256(rgba).hexdigest()
    if len(rgba)!=4*w*h or m["hashes"][level]!=digest:
        raise ValueError("Wrong source plane")
    if (m["cutoff"]!=0 or m["encoding"] not in ("linear-straight","srgb-straight") or w%4 or h%4
            or min(rgba[3::4])!=255):
        return None
    image = Image.frombytes("RGBA",(w,h),rgba)
    out = BytesIO()
    image.convert("RGB").save(out,format="DDS",pixel_format="DXT1")
    dds = out.getvalue()
    if dds[:4]!=b"DDS " or dds[84:88]!=b"DXT1" or len(dds)!=128+w*h//2:
        raise ValueError("Unexpected DDS layout")
    if Image.open(BytesIO(dds)).convert("RGBA").getextrema()[3]!=(255,255):
        raise ValueError("Encoder introduced transparency")
    blocks = dds[128:]
    meta = dict(schema=1,width=w,height=h,encoding=m["encoding"],rgba_sha256=digest,
                bytes=len(blocks),sha256=sha256(blocks).hexdigest())
    return json.dumps(meta,sort_keys=True,separators=(",",":")).encode(),blocks


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index",type=Path)
    parser.add_argument("level",type=int)
    parser.add_argument("rgba",type=Path)
    parser.add_argument("output",type=Path,help="new variant directory")
    args = parser.parse_args()
    if args.index.stat().st_size>4096 or args.rgba.stat().st_size>67108864:
        parser.error("Input exceeds asset limits")
    result = cook(args.index.read_bytes(),args.level,args.rgba.read_bytes())
    if result is None:
        print("RGBA only")
    else:
        side,data = result
        args.output.mkdir()
        (args.output/"color.bc1").write_bytes(data)
        (args.output/"color.json").write_bytes(side)
        print(sha256(side).hexdigest())
