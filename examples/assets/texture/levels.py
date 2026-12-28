"""Trusted fixture publication, then read only selected levels via the platform ABI."""
import ctypes as c
from hashlib import sha256
import json
from pathlib import Path

import numpy as np


def selected_levels(sample,full):
    folder = Path("box")
    # Pin generated metadata before the delivery phase. Production callers
    # keep this digest separately in trusted application build metadata.
    packed = (folder/"upload.bin").read_bytes()
    offset = 0
    hashes = []
    for i in range(9):
        end = offset+4*(256>>i)**2
        hashes.append(sha256(packed[offset:end]).hexdigest())
        offset = end
    metadata = (folder/"mips.json").read_bytes()
    assert offset==len(packed)
    assert json.loads(metadata)==dict(schema=1,width=256,height=256,encoding="srgb-straight",cutoff=0,hashes=hashes)
    expected = sha256(metadata).hexdigest()
    del packed
    pin = json.dumps(expected).encode()
    platform = c.CDLL("./sample.so")
    platform.bs_files_root.argtypes = [c.c_char_p,c.c_size_t]
    platform.bs_files_root.restype = c.c_int64
    platform.bs_files_read.argtypes = [c.c_uint,c.c_char_p,c.c_size_t,c.c_void_p,c.c_size_t]
    platform.bs_files_read.restype = c.c_int64
    platform.bs_files_close.argtypes = [c.c_uint]
    root = platform.bs_files_root(b"box",3)
    assert root>0
    files = []

    def read(name,cap):
        key = name.encode()
        data = c.create_string_buffer(cap)
        n = platform.bs_files_read(root,key,len(key),data,cap)
        assert 0<n<=cap
        files.append(folder/name)
        return data.raw[:n]

    plan = c.CDLL("./libreader.so").selected_plan
    plan.argtypes = [c.c_void_p,c.c_size_t]*2+[c.c_uint]+[c.c_void_p,c.c_size_t]*2
    ops = np.zeros((7,8),np.uint32)
    shader = Path("web/sampling.wgsl").read_bytes()
    records = []
    try:
        index = read("mips.json",4096)
        for level in (5,3,0):
            size = 4*(256>>level)**2
            data = read(f"level-{level}.rgba",size)
            assert len(data)==size

            def prepare(payload,metadata=index):
                return plan(metadata,len(metadata),pin,len(pin),level,payload,len(payload),ops.ctypes.data,7)

            assert not prepare(data[:-1])
            assert not prepare(bytes([data[0]^1])+data[1:])
            assert not prepare(data,index.replace(b"srgb-straight",b"linear-straight"))
            assert prepare(data)==1
            native = np.empty(20,np.float32)
            sample(ops.ctypes.data,data,len(data),shader,native.ctypes.data,1)
            assert np.array_equal(native,np.array(full[20*level:20*(level+1)],np.float32))
            records.append(dict(level=level,bytes=size,native=native.tolist()))
    finally:
        assert platform.bs_files_close(root)==1
    print("Native selected levels",len(index),"index bytes",[r["bytes"] for r in records])
    Path("web/selection.json").write_text(json.dumps(dict(pin=expected,records=records)))
    return files
