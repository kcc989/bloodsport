"""Check both negotiated and default devices against decoded BC1 and RGBA."""
import ctypes as c
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image
from cook_bc1 import cook


def reference(image,srgb):
    a = np.asarray(image,dtype=float)/255
    if srgb:
        rgb = a[:,:,:3]
        a[:,:,:3] = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    h,w,_ = a.shape
    rows = []
    for u,v in [(0,0),(1,1),(.5,.5),(.125,.375),(.75,.25)]:
        x,y = np.clip([u*w-.5,v*h-.5],0,[w-1,h-1])
        i,j = int(x),int(y)
        row = lambda k: a[k,i]*(1-x+i)+a[k,min(i+1,w-1)]*(x-i)
        rows.extend(row(j)*(1-y+j)+row(min(j+1,h-1))*(y-j))
    return np.array(rows)


def fixtures():
    yield "box",Path("box/mips.json").read_bytes(),Path("box/level-0.rgba").read_bytes()
    for w in [8,7]:
        raw = bytes(v for i in range(w*8) for v in (i*4,200-i,100+i,255))
        hashes = [sha256(raw).hexdigest()]+[sha256(bytes(4*max(1,w>>i)*(8>>i))).hexdigest() for i in range(1,4)]
        meta = dict(schema=1,width=w,height=8,encoding="linear-straight",cutoff=0,hashes=hashes)
        for fmt in ("xyz-normal","linear-cutout","linear-straight"):
            data = raw if fmt!="linear-straight" else raw[:3]+b"\x80"+raw[4:]
            m = dict(meta,encoding=fmt,cutoff=128 if fmt=="linear-cutout" else 0,
                     hashes=[sha256(data).hexdigest(),*hashes[1:]])
            assert cook(json.dumps(m).encode(),0,data) is None
        yield f"linear{w}",json.dumps(meta).encode(),raw


def variants():
    host = c.CDLL("./sample.so")
    host.end_colors.restype = None
    sample = host.color_taps
    sample.restype = None
    sample.argtypes = [c.c_void_p,c.c_void_p,c.c_uint,c.c_char_p,c.c_void_p]
    plan = c.CDLL("./libreader.so").color_plan
    plan.argtypes = [c.c_void_p,c.c_size_t]*3+[c.c_uint]*3+[c.c_void_p,c.c_size_t]*2
    shader = Path("web/variants.wgsl").read_bytes()
    ops = np.zeros((9,8),np.uint32)
    records = []
    for name,index,raw in fixtures():
        meta = json.loads(index)
        w,h = meta["width"],meta["height"]
        srgb = meta["encoding"]=="srgb-straight"
        side,blocks = cook(index,0,raw) or (b"",b"")
        assert bool(blocks)==(w%4==0)
        pins = dict(index=sha256(index).hexdigest(),side=sha256(side).hexdigest())
        keys = json.dumps(pins).encode()
        image = Image.frombytes("RGBA",(w,h),raw)
        refs = {"raw":reference(image,srgb)}
        if blocks:
            # Decode the exact shipped blocks with Pillow's DDS reader.
            header = BytesIO()
            image.convert("RGB").save(header,format="DDS",pixel_format="DXT1")
            decoded = Image.open(BytesIO(header.getvalue()[:128]+blocks)).convert("RGBA")
            refs["bc"] = reference(decoded,srgb)
            print(name,"BC1 bytes",len(blocks),"max five-tap loss",abs(refs["bc"]-refs["raw"]).max())
        for suffix,data in [("index",index),("side",side),("raw",raw),("bc",blocks)]:
            Path("web",name+"."+suffix).write_bytes(data)
        native = {}
        for request in [0,1]:
            enabled = host.begin_colors(request)
            try:
                probe(host,name,index,side,keys,raw,blocks,refs,enabled,shader)
                if enabled and blocks:
                    for field,value in dict(schema=2,width=w+4,bytes=len(blocks)+8,sha256="bad").items():
                        bad = json.dumps(dict(json.loads(side),**{field:value})).encode()
                        key = json.dumps(dict(pins,side=sha256(bad).hexdigest())).encode()
                        assert plan(index,len(index),bad,len(bad),key,len(key),0,enabled,1,
                                    b"",0,ops.ctypes.data,9)==len(raw)

                def check(payload,prefer,metadata=side):
                    return plan(index,len(index),metadata,len(metadata),keys,len(keys),0,enabled,prefer,
                                payload,len(payload),ops.ctypes.data,9)

                assert check(b"",1,side+b"!")==len(raw)
                for prefer in [0,1,0]:
                    bc = bool(enabled and prefer and blocks)
                    fmt = "bc" if bc else "raw"
                    payload = blocks if bc else raw
                    assert check(b"",prefer)==len(payload)
                    assert not check(payload[:-1],prefer)
                    assert not check(bytes([payload[0]^1])+payload[1:],prefer)
                    taps = np.empty(20,np.uint8)
                    if bc:
                        assert check(raw,0)==len(raw)
                    if native and prefer:
                        sample(None,None,0,None,taps.ctypes.data)
                        assert np.array_equal(taps/255,native["raw"])
                    assert check(payload,prefer)==len(payload)
                    assert ops[1,6]==(4+srgb if bc else 2 if srgb else 0)
                    sample(ops.ctypes.data,payload,len(payload),shader,taps.ctypes.data)
                    err = abs(taps/255-refs[fmt]).max()
                    assert err<.012,(name,fmt,err,taps,refs[fmt])
                    if bc:
                        print("Native BC1 reference error",err)
                    native[fmt] = (taps/255).tolist()
                print("Native",name,"BC1 enabled",enabled,"preferred",bool(enabled and blocks))
            finally:
                host.end_colors()
        records.append(dict(name=name,pins=pins,size=len(raw),available=bool(blocks),native=native,
                            refs={k:v.tolist() for k,v in refs.items()}))
    Path("web/variants.json").write_text(json.dumps(records))


def probe(host,name,index,side,keys,raw,blocks,refs,enabled,fragment):
    plan = c.CDLL("./libreader.so").compute_plan
    plan.argtypes = [c.c_void_p,c.c_size_t]*3+[c.c_uint]*3+[c.c_void_p,c.c_size_t]*2
    run = host.probe_taps
    run.argtypes = [c.c_void_p,c.c_void_p,c.c_uint,c.c_char_p,c.c_char_p,c.c_int,c.c_void_p,c.c_void_p]
    run.restype = None
    compute = Path("web/sampling.wgsl").read_bytes()
    ops = np.zeros((13,8),np.uint32)
    taps = np.empty(20,np.float32)
    pixels = np.empty(20,np.uint8)
    eligible = bool(enabled and blocks)
    results = []
    for order in range(4):
        passed = eligible and len(results)==3 and all(results)
        bc = eligible and (order!=3 or passed)
        payload = blocks if bc else raw
        expected = refs["bc" if bc else "raw"]
        args = [index,len(index),side,len(side),keys,len(keys),enabled,order,int(passed)]
        assert plan(*args,b"",0,ops.ctypes.data,13)==len(payload)
        assert plan(*args,payload,len(payload),ops.ctypes.data,13)==len(payload)
        mixed = order in (1,2)
        run(ops.ctypes.data,payload,len(payload),fragment,compute,mixed,taps.ctypes.data,pixels.ctypes.data)
        if mixed:
            assert abs(pixels/255-expected).max()<.012
        ok = bool(abs(taps-expected).max()<.012)
        if not bc or order==3:
            assert ok,(name,order)
        results.append(ok)
    print("Native probe",name,"BC1" if eligible else "RGBA",results[:3],"selected","BC1" if bc else "RGBA")
