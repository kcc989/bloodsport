"""Timeline replay and end-to-end timing. All exported fields are exact u32."""
import ctypes as c
from pathlib import Path
from statistics import median
import sys
from time import perf_counter


def frames(raw):
    assert len(raw) == 18+42*raw[0]
    assert raw[2:18] == [1,0,4,0, 2,0,4,0, 3,0,4,0, 4,0,52,0]
    return {raw[i]+raw[1]: raw[i:i+42] for i in range(18,len(raw),42)}


def inspect(rows):
    full, gap, capped, replay = map(frames,rows)
    assert list(full) == list(range(9))
    assert [v[3] for v in full.values()] == [0,48,96,96,96,96,96,48,48]
    assert [v[4] for v in full.values()] == [0,48,48,0,96,96,0,48,0]
    assert all(v[5]==0 and not any(v[14::9]) for v in full.values())
    assert full[4][24:33] == [0,1,1,0,6,12,0,1,0]
    assert full[5][15:19] == [0,0,1,1] and full[5][33:36] == [1,1,0]
    assert all(full[i][12] for i in range(2,9))
    assert 4 not in gap and gap[5][1]==1 and not gap[5][12]
    assert list(capped)==list(range(3,9)) and capped[8][2]==3
    assert capped[4][5]==(93<<16)+91
    assert capped[4][24:27]==[2,1,0] and not capped[4][31]
    assert replay[3][0]==0 and replay[3][3:5]==[96,0]
    for step in range(4,9):
        assert replay[step][1:]==full[step][1:]


def native(lib):
    app=c.CDLL(str(Path(lib).resolve()))
    f=app.timeline_run
    f.argtypes=[c.c_uint32,c.c_void_p,c.c_size_t]
    f.restype=c.c_uint32
    buf=(c.c_uint32*396)()
    assert not f(6,buf,len(buf)) and not f(0,buf,395)
    rows=[]
    for mode in range(4):
        n=f(mode,buf,len(buf))
        rows.append(list(buf[:n]))
        assert f(mode,buf,len(buf))==n and list(buf[:n])==rows[-1]
    inspect(rows)
    samples=[[],[]]
    for i in range(12):
        for k in (i%2,1-i%2):
            start=perf_counter()
            assert f(4+k,buf,len(buf))==1
            if i>=2:
                samples[k].append((perf_counter()-start)*1000)
    print('Timeline native ms (solver, with ring)',list(map(median,samples)))
    app.timeline_open.restype=c.c_uint64
    app.timeline_sample.argtypes=app.network_close.argtypes=[c.c_uint64]
    w=app.timeline_open()
    assert w
    costs=[]
    for _ in range(12):
        start=perf_counter()
        assert app.timeline_sample(w)==100
        costs.append((perf_counter()-start)*10000)
    assert app.network_close(w)
    print('Timeline native µs per single frame capture',median(costs[2:]))
    return rows


def browser(page,lib):
    page.wait_for_function("window.timelineTest!==undefined")
    rows=native(lib)
    actual=page.evaluate('()=>[0,1,2,3].map(timelineTest.read)')
    assert actual==rows and page.evaluate('()=>[0,1,2,3].map(timelineTest.read)')==rows
    samples=page.evaluate("""()=>{
        const samples=[[],[]]
        for(let i=0;i<12;i++)for(const k of [i%2,1-i%2]){
            const start=performance.now()
            if(timelineTest.cost(4+k)!==1)throw Error("timeline cost run failed")
            if(i>=2)samples[k].push(performance.now()-start)
        }
        return samples
    }""")
    print('Timeline browser ms (solver, with ring)',list(map(median,samples)))
    costs=page.evaluate("""()=>{
        const app=timelineTest.app,w=app.timeline_open(),costs=[]
        for(let i=0;i<12;i++){
            const start=performance.now()
            if(app.timeline_sample(w)!==100)throw Error("timeline sample failed")
            costs.push((performance.now()-start)*10)
        }
        if(!app.network_close(w))throw Error("timeline close failed")
        return costs
    }""")
    print('Timeline browser µs per single frame capture',median(costs[2:]))
    assert '5 → 10'  in page.inner_text('#detail')
    page.locator('#f5').click()
    assert 'Removed' in page.inner_text('#detail')
    for mode,word in [('1','Skipped'),('2','omitted'),('3','Restored')]:
        page.locator('#mode').select_option(mode)
        assert word in page.inner_text('#status')
    assert not page.locator('#f4').is_disabled()


if __name__=='__main__':
    native(sys.argv[1])
