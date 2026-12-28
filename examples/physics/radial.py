"""BPSC4 writer/reader, structural rejection and portable restart probe."""
import ctypes as c
import math
from pathlib import Path
import struct
import subprocess
import sys


def app(path):
    lib = c.CDLL(str(Path(path).resolve()))
    lib.radial_write.argtypes = lib.rig_valid.argtypes = [c.c_void_p, c.c_size_t]
    lib.radial_load.argtypes = lib.rig_valid.argtypes * 2
    return lib


def fixtures(raw):
    assert len(raw) == 440 and raw[:8] == b'BPSC\x04\0\0\0'
    assert struct.unpack_from('<f', raw, 168) == (2.,)
    assert struct.unpack_from('<I3f', raw, 200) == struct.unpack('<I3f', struct.pack('<I3f', 1,.4,.25,.3))
    assert struct.unpack_from('<4I',raw,292) == (100,10,20,4)
    assert struct.unpack_from('<I4f',raw,332) == (1,2.5,12,2,20)
    assert struct.unpack_from('<4I',raw,352) == (200,20,30,5)
    assert struct.unpack_from('<I',raw,400) == (1,)
    def put(data, offset, value):
        return data[:offset] + struct.pack('<I',value) + data[offset+4:]
    # The same graph with no pairs, then remove the radial links entirely.
    empty = raw[:400] + bytes(4)
    legacy = put(raw[:292],24,0)
    v2 = put(legacy,4,2)
    v3 = put(legacy,4,3) + raw[400:]
    good = [raw,empty,v2,v3]
    bad = [legacy + bytes(4),put(v3,4,4),put(v2,4,3)+bytes(4),raw+b'\0',
           put(put(raw,296,20),300,10),put(raw,4,3),put(raw[:400],4,2)]
    for off, value in [(4,5),(304,6),(332,2),(336,0),(340,0x7f800000),
                       (344,0xbf800000),(348,0x7fc00000),(364,4),(392,2),
                       (396,0),(396,0x7fc00000),(400,4097),(360,99)]:
        bad.append(put(raw,off,value))
    return good,bad


def check(rows):
    assert len(rows)==960 and all(map(math.isfinite,rows))
    assert rows[2]>.99 and rows[478]<.26 and max(rows[1::4])>2.54
    assert max(rows[3:480:4])==0
    drift=max(rows[483::4])
    assert drift < .001
    print("BPSC4 restart peak L1 position difference (m)",drift)


def native(lib,raw):
    good,bad = fixtures(raw)
    for data in good:
        assert lib.rig_valid(data,len(data))==1
    for data in bad:
        assert lib.rig_valid(data,len(data))==0
    for size in range(len(raw)):
        assert lib.rig_valid(raw,size)==0
    rows=(c.c_float*960)()
    assert lib.radial_load(raw,len(raw),rows,len(rows))==1
    check(list(rows))
    return list(rows)


def browser(page,path):
    raw = path.with_name("radial.bpsc").read_bytes()
    good,bad = fixtures(raw)
    rows = page.evaluate("""async ([good,bad]) => {
        async function load(name,env={}) {
            const {instance}=await WebAssembly.instantiate(await(await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop',await load('solver'))
        const p=app.blood_alloc(512,16), q=app.blood_alloc(3840,16)
        if(!p||!q) throw Error('allocation')
        const raw=good[0]
        const buf=()=>new Uint8Array(app.memory.buffer,p,512)
        if(app.radial_write(p,512)!==raw.length || raw.some((v,i)=>buf()[i]!==v))
            throw Error('writer mismatch')
        for(let i=0;i<raw.length;i++) if(app.rig_valid(p,i)) throw Error('truncation')
        for(const group of [bad,good]) for(const data of group) {
            buf().set(data)
            if(app.rig_valid(p,data.length)!==Number(group===good)) throw Error('validation')
        }
        buf().set(raw)
        if(app.radial_load(p,raw.length,q,960)!==1) throw Error('load')
        const result=Array.from(new Float32Array(app.memory.buffer,q,960))
        app.blood_free(p,512)
        app.blood_free(q,3840)
        return result
    }""",[[list(x) for x in group] for group in (good,bad)])
    check(rows)
    error=max(abs(a-b) for a,b in zip(rows,native(app(path),raw)))
    print("BPSC4 cross-host difference",error)
    assert error < .0001


if __name__=='__main__':
    lib=app(sys.argv[1])
    path=Path(sys.argv[1]).with_name('radial.bpsc')
    if len(sys.argv)==2:
        buf=(c.c_uint8*512)()
        n=lib.radial_write(buf,len(buf))
        assert n==440 and lib.radial_write(buf,n-1)==0
        path.write_bytes(bytes(buf[:n]))
        subprocess.run([sys.executable,*sys.argv,'reader'],check=True)
    else:
        native(lib,path.read_bytes())
