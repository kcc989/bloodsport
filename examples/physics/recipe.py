"""Run the same BPSC5 consumer against the demo or an installed physics kit."""
import ctypes as c
import math
import os
from pathlib import Path
import struct
import sys


def check(rows):
    assert len(rows)==543 and all(map(math.isfinite, rows))
    # Unit cube plus 2 kg box 2 m away. Izz = 1/6 + 5/6 + (2/3)*4.
    assert abs(rows[0]-3)<1e-6 and abs(rows[1]-4/3)<1e-6 and abs(rows[2]-3/11)<1e-6
    assert min(rows[3::3]) < -.2 and max(map(abs, rows[4::3])) > .5
    drift=max(rows[5::3])
    assert drift < .0001
    print('BPSC5 live rebake vs authored maximum XYZ L1 error (m)', drift)


def native(path):
    lib=c.CDLL(str(Path(path).resolve()))
    lib.recipe_write.argtypes=[c.c_void_p,c.c_size_t]
    lib.recipe_load.argtypes=lib.recipe_write.argtypes*2
    data=(c.c_uint8*512)()
    n=lib.recipe_write(data,len(data))
    assert n==404 and lib.recipe_write(data,n-1)==0
    raw=bytes(data[:n])
    assert raw[:8]==b'BPSC\x05\x00\x00\x00'
    assert struct.unpack_from('<III',raw,124)==(2,1,28)
    rows=(c.c_float*543)()
    assert lib.recipe_load(raw,n,rows,len(rows))==1
    check(list(rows))
    return raw,list(rows)


def browser(page,path):
    raw,expected=native(path)
    rows=page.evaluate("""async raw => {
        async function load(name,env={}) {
            const {instance}=await WebAssembly.instantiate(await(await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop',await load('solver'))
        const p=app.blood_alloc(512,16), q=app.blood_alloc(2172,16)
        if(!p||!q) throw Error('allocation')
        if(app.recipe_write(p,512)!==raw.length) throw Error('writer')
        const data=new Uint8Array(app.memory.buffer,p,512)
        if(raw.some((v,i)=>data[i]!==v)) throw Error('bytes')
        data.set(raw)
        if(app.recipe_load(p,raw.length,q,543)!==1) throw Error('reader')
        const rows=Array.from(new Float32Array(app.memory.buffer,q,543))
        app.blood_free(p,512)
        app.blood_free(q,2172)
        return rows
    }""",list(raw))
    check(rows)
    error=max(abs(a-b) for a,b in zip(expected,rows))
    print('BPSC5 cross-host difference',error)
    assert error < .0001


if __name__=='__main__':
    path=Path(sys.argv[1])
    if "--stream" in sys.argv:
        import stream
        stream.native(path.resolve())
    raw,_=native(path)
    path.with_name('recipe.bpsc').write_bytes(raw)
    if '--web' in sys.argv:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            host=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
            page=host.new_page()
            page.route('http://kit.test/',lambda r:r.fulfill(body='<html></html>',content_type='text/html'))
            for name in ['drop.wasm','solver.wasm']:
                page.route('http://kit.test/'+name,lambda r:r.fulfill(
                    body=path.with_name(r.request.url.split('/')[-1]).read_bytes(),content_type='application/wasm'))
            page.goto('http://kit.test/')
            browser(page,path)
            if "--stream" in sys.argv:
                stream.browser(page,path.resolve())
            host.close()
