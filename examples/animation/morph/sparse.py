"""Derive sparse and split-buffer variants from the CC0 cube's test binding."""
from copy import deepcopy
import ctypes as c
import json
from statistics import median
from time import perf_counter


def test_prepared(bound,binary,encode,sample,reference,web):
    meta = deepcopy(bound)
    base = binary+b"X"  # Exercise padding between separately resolved buffers.
    patches = bytearray()
    def view(data):
        patches.extend(bytes(-len(patches)%4))
        meta["bufferViews"].append(dict(buffer=1,byteOffset=len(patches),byteLength=len(data)))
        patches.extend(data)
        return len(meta["bufferViews"])-1

    # Dense base override, implicit zero base, sparse scalars and both skin attributes.
    for index,width in [(4,12),(6,12),(8,12),(11,4),(12,4),(13,4)]:
        a = meta["accessors"][index]
        v = meta["bufferViews"][a["bufferView"]]
        start = v.get("byteOffset",0)
        rows = [binary[start+i*width:start+(i+1)*width] for i in range(a["count"])]
        keys = [i for i,x in enumerate(rows) if any(x)] or [0]
        if index != 6:
            del a["bufferView"]
        a["sparse"] = dict(count=len(keys),indices=dict(bufferView=view(bytes(keys)),componentType=5121),
                           values=dict(bufferView=view(b"".join(rows[i] for i in keys))))
    meta["buffers"] = [dict(uri="base.bin",byteLength=len(base)),dict(uri="patch.bin",byteLength=len(patches))]
    flat = deepcopy(meta)
    pad = bytes(-len(base)%4)
    flat_bytes = base+pad+patches
    flat["buffers"] = [dict(byteLength=len(flat_bytes))]
    for v in flat["bufferViews"]:
        if v["buffer"]==1:
            v.update(buffer=0,byteOffset=v["byteOffset"]+len(base)+len(pad))

    sparse = encode(flat,flat_bytes)
    payload = base+patches
    doc = json.dumps(meta).encode()
    (web/"sparse.glb").write_bytes(sparse)
    (web/"split.gltf").write_bytes(doc)
    (web/"base.bin").write_bytes(base)
    (web/"patch.bin").write_bytes(patches)

    call = c.CDLL("./view.so").prepared
    call.argtypes = [c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t,c.c_uint64,c.c_uint64,
                     c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
    call.restype = c.c_uint
    times = (c.c_float*len(sample))(*sample)
    out = (c.c_float*(4+72*len(sample)))()
    def run(data=doc,bin_data=payload,limit=65536):
        return call(data,len(data),bin_data,len(bin_data),len(base) if bin_data else 0,
                    limit,times,len(times),out,len(out))
    assert run(encode(bound,binary),b"")
    assert list(out[:4])==list((c.c_float*4)(*bound["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"]))
    expected = bytes(out)
    (web/"expected.bin").write_bytes(expected)
    for i in range(len(sample)):
        for j in range(24):
            k = 4+72*i+3*j
            r = (len(sample)+i)*218+2+j*9
            assert list(out[k:k+3])==reference[r:r+3]
    assert run(sparse,b"") and bytes(out)==expected
    assert run() and bytes(out)==expected
    assert not run(limit=len(flat_bytes)) and not run(bin_data=payload[:-1])
    assert not run(doc.replace(b"patch.bin",b"other.bin"))
    bad = deepcopy(meta)
    bad["bufferViews"][0]["byteOffset"] = len(base)-4
    assert not run(json.dumps(bad).encode())
    bad = deepcopy(meta)
    bad["accessors"][4]["sparse"]["count"] = 25
    assert not run(json.dumps(bad).encode())
    for ids in [bytes([0,0]),bytes([3,2]),bytes([255,1])]:
        assert not run(bin_data=base+ids+patches[2:])
    for label,data,bin_data in [("dense",encode(bound,binary),b""),("sparse",sparse,b""),("split",doc,payload)]:
        costs = []
        for _ in range(11):
            start = perf_counter()
            for _ in range(25):
                assert run(data,bin_data)
            costs.append((perf_counter()-start)*1e6/25)
        print(label,"native median us per import and 72 poses",median(costs),flush=True)
