"""Use the existing mesh cooker for selected world-space poses."""
import ctypes as c
from pathlib import Path
import struct
import json


def snapshots(web, parts, sample, reference, indices):
    lib = c.CDLL("./view.so")
    lib.snapshot.argtypes = [c.c_void_p,c.c_size_t,c.c_float,c.c_void_p,c.c_size_t]
    lib.snapshot.restype = c.c_uint
    lib.restore.argtypes = [c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
    lib.restore.restype = c.c_uint
    lib.image.argtypes = [c.c_void_p,c.c_size_t,c.c_uint64,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
    lib.image.restype = c.c_uint
    data = (web/"sparse.glb").read_bytes()
    buffer = (c.c_ubyte*65536)()
    vertices = (c.c_float*(24*8))()
    ids = (c.c_uint*36)()
    for i,t in enumerate(sample[:3]):
        count = lib.snapshot(data,len(data),t,buffer,len(buffer))
        assert count>0
        assert lib.restore(buffer,count,vertices,len(vertices),ids,len(ids))
        assert list(ids)==list(indices)
        for j in range(24):
            at = (len(sample)+i)*218+2+9*j
            p = reference[at:at+3]
            x,y,z = reference[at+3:at+6]
            length = (x*x+y*y+z*z)**0.5
            expected = p+[-y/length,x/length,z/length]
            assert max(abs(a-b) for a,b in zip(vertices[8*j:8*j+6],expected))<1e-5
        (web/f"{i}.bmas").write_bytes(bytes(buffer[:count]))
        buffer[count-1] ^= 1
        assert not lib.restore(buffer,count,vertices,len(vertices),ids,len(ids))
    end = 20+struct.unpack_from("<I",parts,12)[0]
    doc = json.loads(parts[20:end])
    view = doc["bufferViews"][doc["images"][0]["bufferView"]]
    start = end+8+view.get("byteOffset",0)
    for part in [0,1]:
        tint = (c.c_float*4)()
        n = lib.image(parts,len(parts),part,buffer,len(buffer),tint,len(tint))
        assert n==view["byteLength"] and bytes(buffer[:n])==parts[start:start+n]
        assert list(tint)==doc["materials"][part]["pbrMetallicRoughness"]["baseColorFactor"]
    print("snapshot bytes",count,"image bytes",n,flush=True)
