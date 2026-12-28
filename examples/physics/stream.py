"""Compare scalar removal with checked batches including load, query and close."""
import ctypes as c
import statistics
import time
import sys


def check(rows):
    assert len(rows)==128
    for i in range(0,128,4):
        end,start,ray,sweep=rows[i:i+4]
        assert (end,start,ray)==(-1,1,1.75) and abs(sweep-1.65)<1e-5


def native(path):
    lib=c.CDLL(str(path))
    lib.stream_trace.argtypes=[c.c_uint32,c.c_void_p,c.c_size_t]
    lib.stream_cycle.argtypes=[c.c_uint32,c.c_uint32]
    rows=(c.c_float*128)()
    assert lib.stream_trace(0,rows,127)==0 and lib.stream_cycle(4097,1)==0
    assert lib.stream_trace(0,rows,128)==1
    expected=list(rows)
    check(expected)
    assert lib.stream_trace(1,rows,128)==1 and list(rows)==expected
    for n in (64,512,1024):
        samples=[[],[]]
        for i in range(10):
            for mode in (i%2,1-i%2):
                start=time.perf_counter_ns()
                assert lib.stream_cycle(n,mode)==1
                if i: samples[mode].append((time.perf_counter_ns()-start)/1e6)
        print('Stream native',n,'median ms scalar / batch',*[statistics.median(v) for v in samples])
    trace=(c.c_float*4096)()
    lib.chunk_trace.argtypes=lib.stream_trace.argtypes
    lib.chunk_setup.restype=c.c_uint64
    lib.chunk_steps.argtypes=lib.chunk_close.argtypes=[c.c_uint64]
    assert lib.chunk_trace(0,trace,4096)==1
    reference=list(trace)
    assert lib.chunk_trace(1,trace,4096)==1 and reference==list(trace)
    for i in range(1024):
        ray,x,y,count=reference[4*i:4*i+4]
        assert abs(ray-(1.1 if i%2 else 1.3))<1e-5 and .445<y<.451 and count==4
        assert x>0 and (i==0 or x>reference[4*i-3])
    samples=[[],[],[],[]]
    for i in range(8):
        for mode in (i%2,1-i%2):
            start=time.perf_counter_ns()
            world=lib.chunk_setup(mode)
            ready=time.perf_counter_ns()
            assert world and lib.chunk_steps(world)==1024
            done=time.perf_counter_ns()
            assert lib.chunk_close(world)==1
            if i:
                samples[mode].append((ready-start)/1e6)
                samples[mode+2].append((done-ready)/1e6)
    print('Chunk native setup scalar/batch, eight steps scalar/batch ms',*[statistics.median(v) for v in samples])
    return expected,reference


def browser(page,path):
    expected,reference=native(path)
    rows,samples,traces,times=page.evaluate("""async () => {
        async function load(name,env={}) {
            const {instance}=await WebAssembly.instantiate(await(await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop')
        const p=app.blood_alloc(512,16)
        if(!p) throw Error('allocation')
        const rows=[]
        for(const m of [0,1]){
            const code=app.stream_trace(m,p,128)
            if(code!==1) throw Error('stream '+code)
            rows.push(Array.from(new Float32Array(app.memory.buffer,p,128)))
        }
        app.blood_free(p,512)
        const results=[]
        for(const n of [64,512,1024]){
            const samples=[[],[]], repeats=n===64?8:1
            for(let i=0;i<10;i++)for(const m of [i%2,1-i%2]){
                const start=performance.now()
                for(let j=0;j<repeats;j++)if(app.stream_cycle(n,m)!==1)throw Error('cycle')
                if(i)samples[m].push((performance.now()-start)/repeats)
            }
            results.push([n,...samples])
        }
        const q=app.blood_alloc(16384,16)
        if(!q)throw Error('allocation')
        const traces=[]
        for(const m of [0,1]){
            const code=app.chunk_trace(m,q,4096)
            if(code!==1)throw Error('chunk '+code)
            traces.push(Array.from(new Float32Array(app.memory.buffer,q,4096)))
        }
        app.blood_free(q,16384)
        const times=[[],[],[],[]]
        for(let i=0;i<8;i++)for(const m of [i%2,1-i%2]){
            const start=performance.now()
            const world=app.chunk_setup(m)
            const ready=performance.now()
            if(!world||app.chunk_steps(world)!==1024)throw Error('contact count')
            const done=performance.now()
            if(!app.chunk_close(world))throw Error('close')
            if(i){times[m].push(ready-start);times[m+2].push(done-ready)}
        }
        return [rows,results,traces,times]
    }""")
    assert rows[0]==rows[1]==expected
    assert traces[0]==traces[1]==reference
    print('Chunk Chromium setup scalar/batch, eight steps scalar/batch ms',*[statistics.median(v) for v in times])
    for n,a,b in samples:
        print('Stream Chromium',n,'median ms scalar / batch',statistics.median(a),statistics.median(b))


if __name__=='__main__':
    native(sys.argv[1])
