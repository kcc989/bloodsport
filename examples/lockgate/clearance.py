"""Compare caller-selected Recast bakes and upright Rapier capsules."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import math
import shutil
from statistics import median
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
lib=c.CDLL(str(folder/"run.so"))
mesh=lib.lockgate_profile_mesh
mesh.argtypes=[c.c_float,c.c_float,c.c_void_p,c.c_size_t]
mesh.restype=c.c_uint32
variant=lib.lockgate_variant
variant.argtypes=mesh.argtypes
variant.restype=c.c_bool
route=lib.lockgate_profile_route
route.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32,c.c_void_p,c.c_size_t]
route.restype=c.c_int
stream=lib.lockgate_profile_stream
stream.argtypes=[c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
stream.restype=c.c_int
drive=lib.lockgate_drive
drive.argtypes=[c.c_float,c.c_float,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
drive.restype=c.c_bool
profiles=[(.2,1.4),(.2,2.1),(.6,1.4),(.6,2.1)]
repeat=1000

def bake(r,h):
    data=(c.c_uint8*1024)()
    size=mesh(r,h,data,len(data))
    assert size
    return bytes(data[:size])

base=bake(*profiles[0])
(folder/"clearance.bsn").write_bytes(base)

def native(r,h):
    data=(c.c_uint8*len(base)).from_buffer_copy(base)
    assert variant(r,h,data,len(base))
    assert bytes(data)==bake(r,h)
    path=(c.c_float*96)()
    times=[]
    for _ in range(5):
        start=perf_counter()
        n=route(data,len(base),repeat,path,len(path))
        times.append((perf_counter()-start)*1000)
        assert 2<=n<=32
    def move(count,height):
        stats=(c.c_float*9)()
        assert drive(r,height,path,3*count,stats,9)
        return list(stats)
    corners=list(path[:3*n])
    if r<.3:
        assert stream(data,len(base),path,len(path))==n and list(path[:3*n])==corners
    stats=move(n,h)
    tall=move(n,2.1)
    path[3:6]=path[3*n-3:3*n]
    return dict(corners=corners,stats=stats,tall=tall,direct=move(2,h),
                recipe=list(data),ms=median(times))

def verify(i,r,h,result):
    path=result["corners"]
    points=list(zip(path[::3],path[1::3],path[2::3]))
    cost=sum(math.dist(a,b) for a,b in zip(points,points[1:]))
    radius,clearance,arrived,z,length,steps,ground,wall,roof=result["stats"]
    assert (radius,clearance)==(math.ceil((r+.06)/.125),math.ceil((h+.03)/.0625))
    assert arrived and not wall and not roof and ground>=steps-2 and abs(length-cost)<.1
    low,high=[(3.5,4.5),(3.5,4.5),(6,9),(10,14)][i]
    assert low+r<z<high-r
    direct=result["direct"]
    if i<2:
        assert direct[2] and not direct[7]
    else:
        assert not direct[2] and direct[7]>0
    if i==2:
        assert not result["tall"][2] and result["tall"][8]>0
    return cost

handler=partial(SimpleHTTPRequestHandler,directory=folder)
with ThreadingHTTPServer(("127.0.0.1",0),handler) as server,sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    for index,(radius,height) in enumerate(profiles):
        ref=native(radius,height)
        actual=page.evaluate("""async ([r,h,repeat])=>{
          const {create}=await import("./engine.mjs");
          const engine=await create();
          try{
            const {api,alloc,adoptRecipe}=engine;
            const base=new Uint8Array(await (await fetch("clearance.bsn")).arrayBuffer());
            const ptr=alloc(base.length/4),path=alloc(96),out=alloc(9);
            const view=(p,n)=>new Float32Array(api.memory.buffer,p,n);
            const bytes=()=>new Uint8Array(api.memory.buffer,ptr,base.length);
            bytes().set(base);
            if(!api.lockgate_variant(r,h,ptr,base.length))throw Error("Invalid size");
            const recipe=bytes().slice();
            const samples=[];
            let n;
            for(let i=0;i<5;i++){
              const start=performance.now();
              const key=adoptRecipe(recipe);
              n=api.lockgate_profile_route(key,repeat,path,96);
              samples.push(performance.now()-start);
              if(n<2||n>32)throw Error("Incomplete route "+n);
            }
            if(r<.3){
              const {recipeCache}=await import("./recipe.mjs");
              const cache=recipeCache(), original=view(path,3*n).slice();
              const split=engine.streamRecipe(cache,0,recipe,[[0,0],[2,0]],2);
              if(!split || api.lockgate_profile_route(split,1,path,96)!==-1)throw Error("gap");
              const row=engine.streamRecipe(cache,split,recipe,[[0,0],[1,0],[2,0]],1);
              if(!row || cache.stats().rasterized!==1 || api.lockgate_profile_route(row,1,path,96)!==n ||
                 !view(path,3*n).every((v,i)=>v===original[i]))throw Error("streamed corners");
              cache.clear();
            }
            function move(count,height){
              if(!api.lockgate_drive(r,height,path,3*count,out,9))throw Error("Physics failed");
              return [...view(out,9)];
            }
            const corners=[...view(path,3*n)],stats=move(n,h),tall=move(n,2.1);
            view(path,96).set(corners.slice(-3),3);
            return {corners,stats,tall,direct:move(2,h),recipe:[...recipe],ms:samples.sort((a,b)=>a-b)[2]};
          }finally{engine.close()}
        }""",[radius,height,repeat])
        cost=verify(index,radius,height,ref)
        assert abs(cost-verify(index,radius,height,actual))<1e-4
        assert actual["recipe"]==ref["recipe"] and actual["corners"]==ref["corners"]
        for key in ("stats","tall","direct"):
            assert all(abs(a-b)<1e-3 for a,b in zip(actual[key],ref[key],strict=True))
        print(radius,height,"cost",cost,"native/web ms",ref["ms"],actual["ms"],
              "stats",ref["stats"],"direct",ref["direct"],"tall",ref["tall"],flush=True)
    browser.close()
    server.shutdown()
