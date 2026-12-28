"""Cross-check the solver graph, native dump, wireframe and Chromium controls."""
import ctypes as c
import math
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

CASES = [(128,1,0), (16,1,0), (0,1,0), (128,0,0), (128,1,14)]


def inspect(data, case):
    cap, sensors, focus = case
    frame, total, count, lines = map(int,data[:4])
    assert frame == 120 and count == min(total,cap) and all(map(math.isfinite,data))
    assert len(data) == 4+14*count+5*lines
    rows = [data[i:i+14] for i in range(4,4+14*count,14)]
    segments = [data[i:i+5] for i in range(4+14*count,len(data),5)]
    assert lines == 12*(97+2*sensors)
    assert sum(line[4] for line in segments) == 24*sensors
    expected = []
    for i in range(2,98):
        expected.append((1 if i<14 else i-12,i))
        if sensors and (i-2)//12 in (1,5):
            expected.append((i,98 if i<26 else 99))
    expected = sorted(pair for pair in expected if not focus or focus in pair)
    assert len(expected) == total and [tuple(r[:2]) for r in rows] == expected[:count]
    for a,b,points,sensor,impulse,ax,ay,bx,by,x,y,nx,ny,gap in rows:
        if sensor:
            assert b>=98 and points==impulse==0 and abs(by-ay)<.125
            continue
        assert b<=97 and points>=1 and impulse>0 and -.005<gap<=0
        assert abs(nx)<1e-5 and abs(ny-1)<1e-5
        assert abs(y-(by-.5))<.003 and abs(x-bx)<.451
        # The sampled solver point must touch the projected bottom face.
        assert any(not flag and abs(y0-y1)<1e-6 and abs(y0-y)<.003
                   and abs(abs(x1-x0)-.9)<1e-5 and abs((x1+x0)/2-bx)<1e-5
                   for x0,y0,x1,y1,flag in segments)
    return rows


def native(lib):
    app=c.CDLL(str(Path(lib).resolve()))
    f=app.network_dump
    f.argtypes=[c.c_uint64]+[c.c_uint32]*3+[c.c_void_p,c.c_size_t]
    app.network_open.restype=c.c_uint64
    app.network_close.argtypes=[c.c_uint64]
    app.network_scan.argtypes=[c.c_uint64,c.c_uint32]
    w=app.network_open()
    buf=(c.c_float*12000)()
    assert w and not f(w,128,1,0,buf,1) and not f(w,128,1,100,buf,len(buf))
    result=[]
    for case in CASES:
        n=f(w,*case,buf,len(buf))
        data=list(buf[:n])
        inspect(data,case)
        assert f(w,*case,buf,len(buf))==n and list(buf[:n])==data
        result.append(data)
    times=[]
    for mode,expected in enumerate((120,120,120,3)):
        samples=[]
        repeats=(20,200,500,2000)[mode]
        for _ in range(12):
            start=perf_counter()
            for i in range(repeats):
                assert app.network_scan(w,mode)==expected
            samples.append((perf_counter()-start)*1e6/repeats)
        times.append(round(median(samples[2:]),2))
    print('Contact scan native median µs (pair loop, full, 16, incident)',times)
    assert app.network_close(w) and not app.network_scan(w,1)
    return result


def browser(page,lib):
    page.wait_for_function('window.network!==undefined')
    reference=native(lib)
    for case,data in zip(CASES,reference):
        rows=page.evaluate('args=>network.dump(...args)',case)
        inspect(rows,case)
        assert rows==page.evaluate('args=>network.dump(...args)',case)
        assert len(data)==len(rows) and max(abs(x-y) for x,y in zip(rows,data))<1e-5
    times=page.evaluate("""()=>[120,120,120,3].map((expected,mode)=>{
        const samples=[], repeats=[20,200,500,2000][mode]
        for(let j=0;j<12;j++){
            const start=performance.now()
            for(let i=0;i<repeats;i++)if(network.scan(mode)!==expected)throw Error('wrong scan count')
            if(j>=2)samples.push((performance.now()-start)*1000/repeats)
        }
        return samples
    })""")
    print('Contact scan Chromium median µs (pair loop, full, 16, incident)',[round(median(t),2) for t in times])
    assert page.locator('tbody tr').count()==120
    page.locator('#limit').select_option('16')
    assert '16 of 120' in page.inner_text('#count')
    canvas=page.locator('canvas')
    bounds=canvas.bounding_box()
    canvas.click(position={'x':85*bounds['width']/1248,'y':677*bounds['height']/900})
    assert page.inner_text('#scope')=='Collider 14' and page.locator('tbody tr').count()==3
    page.locator('#sensors').uncheck()
    assert page.locator('tbody tr').count()==2
    page.locator('#reset').click()
    assert '16 of 96' in page.inner_text('#count')


if __name__=='__main__':
    full = native(sys.argv[1])[0]
    if len(sys.argv) == 3:
        fields = "low high points sensor cached_impulse ax ay bx by x y nx ny separation".split()
        dump = {"frame": int(full[0]), "edges": [dict(zip(fields, row)) for row in inspect(full, CASES[0])]}
        Path(sys.argv[2]).write_text(json.dumps(dump, indent=2, allow_nan=False)+"\n")
