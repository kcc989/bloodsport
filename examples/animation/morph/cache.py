"""Check versioned morph records with and without a skeletal dependency."""
import ctypes as c
from hashlib import sha256
import struct
from statistics import median
from time import perf_counter


def test_cache(web, samples, reference):
    lib = c.CDLL("./view.so")
    cook = lib.cook_record
    load = lib.frames
    cook.argtypes = [c.c_void_p,c.c_size_t]*3
    load.argtypes = [c.c_void_p,c.c_size_t]*5
    cook.restype = load.restype = c.c_uint
    times = (c.c_float*len(samples))(*samples)
    out = (c.c_float*(144*len(samples)))()
    buf = (c.c_ubyte*65536)()
    sizes = (c.c_uint*3)()

    for mode,source in enumerate(["AnimatedMorphCube","sparse"]):
        raw = (web/(source+".glb")).read_bytes()
        def encode():
            count = cook(raw,len(raw),buf,len(buf),sizes,3)
            m,k,r = sizes
            assert count and count==m+k+r and bool(k)==bool(mode)
            return bytes(buf[:m]),bytes(buf[m:m+k]),bytes(buf[m+k:count])
        mesh,clip,record = encode()
        assert encode()==(mesh,clip,record)
        assert record[64:68]==b"MRP1" and (not mode or clip[64:68]==b"CLP1")
        assert record[68:100]==sha256(clip or mesh).digest()
        for suffix,chunk in zip(["mesh","clip","morph"],[mesh,clip,record]):
            if chunk:
                (web/f"{mode}.{suffix}").write_bytes(chunk)

        def decode(m=mesh,k=clip,r=record):
            return load(m,len(m),k,len(k),r,len(r),times,len(samples),out,len(out))
        assert decode()
        peak = 0
        for i in range(len(samples)):
            for j in range(24):
                at = (mode*len(samples)+i)*218+2+j*9
                values = reference[at:at+6]
                if mode:
                    x,y,z = values[3:]
                    norm = (x*x+y*y+z*z)**0.5
                    values[3:] = [-y/norm,x/norm,z/norm]
                k = 144*i+6*j
                peak = max(peak,max(abs(x-y) for x,y in zip(values,out[k:k+6])))
        assert peak<1e-5
        (web/f"{mode}.frames").write_bytes(bytes(out))
        costs = []
        for _ in range(11):
            start = perf_counter()
            for _ in range(25):
                assert decode()
            costs.append((perf_counter()-start)*40000)
        print(source,list(sizes),"peak",peak,"native median us per restore and 72 frames",median(costs),flush=True)
        assert not decode(r=record[:-1]) and not decode(r=record+b"x")
        assert not decode(m=mesh[:-1])
        if clip:
            assert not decode(k=b"") and not decode(k=clip[:-1])
        for at,value in [(64,0),(68,0),(100,1-mode),(104,25),(108,257),(112,0xffffffff),
                         (116,3),(120,8),(124,0x7fc00000),(128,0x7f800000)]:
            bad = bytearray(record)
            struct.pack_into("<I",bad,at,value)
            bad[32:64] = sha256(bad[64:]).digest()
            assert not decode(r=bytes(bad)),at
