"""Measure supported turns around alternating physical walls."""
import ctypes as c
from math import atan2, degrees, hypot, isfinite
from struct import pack
from grade import lib, session, span

run = lib.lockgate_slalom
run.argtypes = ([c.c_uint32]+span)*2+[c.c_float]*4+[c.c_uint32]+span*2
run.restype = c.c_int


def recipe(after):
    xyz, indices = [], []
    # The three partial-width strips leave the fixed wall footprints out.
    for left,right,lo,hi in ((0,5,0,8),(5,6,5,8),(6,8,0,8),(8,9,0,8),
                              (9,10,0,3),(10,14,0,8),(14,15,5,8),(15,20,0,8)):
        first = len(xyz)//3
        for x,z in ((left,lo),(left,hi),(right,hi),(right,lo)):
            xyz.extend([x, .125*x if x<=8 else 1+after*(x-8), z])
        indices.extend(first+i for i in (0,1,2,0,2,3))
    return (pack("<4s4I3f4I",b"BSN2",96,48,0,0,.25,.125,45,16,12,2,2)
            +pack("<96f48I16I",*xyz,*indices,*([65536]*16)))


def native(args):
    base, next_mesh = recipe(.125), recipe(args[0])
    trace = (c.c_float*16000)()
    lines = (c.c_float*384)()
    code = run(0,base,len(base),0,next_mesh,len(next_mesh),*args,trace,len(trace),lines,len(lines))
    return code,list(trace),list(lines)


def cases():
    yield -.125,.25,1,10,0
    yield -.125,.25,1,10,1
    yield .25,.25,1,10,1
    yield -.125,.25,1,4,1
    yield -.125,.25,3,10,1
    yield -.125,1.5,3,10,1
    yield -.125,1.5,3,10,2
    yield -.125,0,0,10,1


def distance(x,z,a,b):
    dx,dz = b[0]-a[0],b[2]-a[2]
    k = min(1,max(0,((x-a[0])*dx+(z-a[2])*dz)/max(1e-12, dx*dx+dz*dz)))
    return hypot(x-a[0]-k*dx,z-a[2]-k*dz)


def verify(args, code, trace, lines):
    after,radius,approach,acceleration,budget = args
    assert all(map(isfinite, trace+lines))
    rows = [trace[j:j+16] for j in range(0,len(trace),16) if trace[j+10]]
    assert rows and not any(trace[16*len(rows):])
    assert code == (1 if radius else 2)
    errors, headings, projected = [], [], []
    previous = 0
    changes = []
    for row in rows:
        x,y,z,vx,vz,fx,fz,ny,hits,offset,n,cursor,px,pz,d,dv = row
        offset,n,cursor = int(offset),int(n),int(cursor)
        assert offset in (0,96,192,288) and offset >= previous
        if offset != previous:
            changes.append(offset-previous)
        if offset-previous == 192:
            assert hypot(x-px,z-pz)>.4
        if offset-previous == 96:
            assert 6.25 <= x < 7.8
        previous = offset
        assert 1<=cursor<n<=32 and abs(hypot(fx,fz)-1)<.001
        assert 0<=dv<=acceleration*.02+.00001 and (ny>.85 or dv==0)
        points = [lines[k:k+3] for k in range(offset,offset+3*n,3)]
        assert abs(hypot(x-points[cursor][0],z-points[cursor][2])-d)<.001
        assert abs(points[-1][1]-(1+10*(after if offset%192 else .125)))<.3
        errors.append(min(distance(x,z,a,b) for a,b in zip(points,points[1:])))
        projected.append(hypot(x-px,z-pz))
        if hypot(vx,vz)>=.5:
            headings.append(abs(degrees(atan2(fx*vz-fz*vx,fx*vx+fz*vz))))
    assert changes == ([192,96] if budget==2 else [96] if budget and radius else [])
    support = sum(r[7]>.85 for r in rows)
    contacts = sum(r[8] for r in rows)
    assert support>.9*len(rows)
    if radius>1 and budget==1:
        assert contacts>0 and max(errors)>.5 and max(projected)>9
    else:
        assert contacts==0
        if budget==2:
            assert max(errors)<.4 and max(projected)<.55
        else:
            assert max(errors)<.13 and max(projected)<.33 and max(headings)<20
    if code == 1:
        x,y,z,vx,vz = rows[-1][:5]
        assert hypot(x-18,z-4)<.06 and rows[-1][7]>.85 and hypot(vx,vz)<.25
        assert abs(y-(1+(x-8)*(after if previous else .125)+.7))<.02
        for centre,side in ((5.5,1),(9.5,-1),(14.5,1)):
            passage = min(rows,key=lambda r:abs(r[0]-centre))
            assert side*(passage[2]-4)>1.15
    else:
        assert len(rows)==1000 and rows[-1][11]==1
    print("steps",len(rows)-1,"support",support,"contacts",contacts,
          "max path error",round(max(errors),4),"max projection",round(max(projected),4),
          "heading mean/max",round(sum(headings)/len(headings),2),round(max(headings),2),flush=True)


def main():
    with session() as page:
        page.evaluate("""async ()=>{
          const {create}=await import("./engine.mjs");
          const {api,adoptRecipe,alloc,close}=await create();
          const p=alloc(16384);
          window.slalom=([base,next,args])=>{
            const key=adoptRecipe(Uint8Array.from(base)), staged=adoptRecipe(Uint8Array.from(next));
            const view=()=>new Float32Array(api.memory.buffer,p,16384);
            view().fill(0);
            try{
              const status=api.lockgate_slalom(key,0,0,staged,0,0,...args,p,16000,p+64000,384);
              return [status,[...view()]];
            }finally{
              const live=!!api.lockgate_chunk_close(key), unused=!!api.lockgate_chunk_close(staged);
              if(live!==(!args[1]||!args[4])||!unused) throw new Error("mesh lifetime");
            }
          };
          window.finish=close;
        }""")
        try:
            for args in cases():
                code, trace, lines = native(args)
                status, web = page.evaluate("args=>window.slalom(args)",
                    [list(recipe(.125)),list(recipe(args[0])),args])
                error = max(abs(a-b) for a,b in zip(trace+lines,web,strict=True))
                print(args,code,status,"max error",error,flush=True)
                assert code==status and error<.001
                verify(args,code,trace,lines)
                assert all(map(isfinite,web))
        finally:
            page.evaluate("()=>window.finish()")


if __name__ == "__main__":
    main()
