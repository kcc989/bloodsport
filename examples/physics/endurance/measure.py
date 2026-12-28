"""Run the long mixed rig with a native and optional Chromium clock."""
import argparse
import ctypes as c
import functools
import http.server
import os
from pathlib import Path
import statistics
import struct
import threading
import math


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy","same-origin")
        self.send_header("Cross-Origin-Embedder-Policy","require-corp")
        super().end_headers()

    def do_GET(self):
        if self.path != "/run":
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type","text/html")
        self.end_headers()
        self.wfile.write(b'<!doctype html><title>Mixed physics endurance</title>')


def rss():
    return int(Path("/proc/self/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")


def native(folder,n,mode,entry="endurance_profile"):
    run=getattr(c.CDLL(str(folder/"long.so")),entry)
    run.argtypes=[c.c_uint32,c.c_uint32,c.c_void_p,c.c_size_t]
    run.restype=c.c_uint32
    buf=(c.c_uint32*(n*16))()
    assert run(n,mode,buf,len(buf)-1)==0
    samples=[]
    stop=threading.Event()
    def sample():
        while not stop.wait(.05):
            samples.append(rss())
    thread=threading.Thread(target=sample)
    thread.start()
    try:
        start=rss()
        status=run(n,mode,buf,len(buf))
        print("Native RSS bytes before / middle / peak / after",start,samples[len(samples)//2] if samples else start,max([start,*samples]),rss())
        assert status==0xffffffff, f"native failure at tick {status}"
    finally:
        stop.set()
        thread.join()
    return list(buf)


def browser(folder,n,mode,entry="endurance_profile"):
    from playwright.sync_api import sync_playwright
    handler=functools.partial(Handler,directory=str(folder))
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                b=p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
                page=b.new_page()
                page.goto(f"http://127.0.0.1:{server.server_port}/run")
                status,values,memory=page.evaluate("""async ([n,mode,entry])=>{
                    if(!crossOriginIsolated) throw Error("isolated timer required")
                    async function load(name,env={}) {
                        const {instance}=await WebAssembly.instantiate(await(await fetch(name+'.wasm')).arrayBuffer(),{env})
                        instance.exports.__wasm_call_ctors?.()
                        return instance.exports
                    }
                    const solver=await load('solver'), memory=[]
                    const sample=()=>memory.push([app.memory.buffer.byteLength,solver.memory.buffer.byteLength])
                    let marks=0
                    const app=await load('long',{...solver,endurance_now(){
                        if((marks++%256)===0)sample()
                        return BigInt(Math.floor(performance.now()*1e6))
                    }})
                    const ptr=app.blood_alloc(16*n*4,16)
                    if(!ptr)throw Error("allocation failed")
                    sample()
                    const status=app[entry](n,mode,ptr,16*n)>>>0
                    sample()
                    return [status,Array.from(new Uint32Array(app.memory.buffer,ptr,16*n)),memory]
                }""",[n,mode,entry])
                print("Chromium",b.version,"WASM bytes [Blood, solver] before / middle / after",memory[0],memory[len(memory)//2],memory[-1])
                b.close()
                assert status==0xffffffff, f"browser failure at tick {status}"
                return values
        finally:
            server.shutdown()


def inspect(values,n,mode):
    assert len(values)==n*16
    def stats(samples):
        s=sorted(samples)
        return [round(t/1000,2) for t in (statistics.median(s),s[int(.95*len(s))])]
    columns=[values[j::16] for j in range(16)]
    ticks=columns[11]
    assert ticks==[1,2,1,4]*(n//4)
    for k in (1,2,4):
        print(k,"substeps µs p50/p95",stats([v for v,t in zip(columns[0],ticks) if t==k]))
    print("Capture µs",stats(columns[1]),"24 pair tracks µs",stats(columns[2][63::16]))
    skipped=[x&255 for x in columns[7]]
    missing_edges=[(x>>8)&4095 for x in columns[7]]
    missing_events=[x>>20 for x in columns[7]]
    print("Edges min/max",min(columns[4]),max(columns[4]),"sensor pairs",min(columns[5]),max(columns[5]),"events",sum(columns[6]),"skips",sum(skipped))
    assert skipped==[int(i%37==13) for i in range(n)]
    for totals,missing in ((columns[4],missing_edges),(columns[6],missing_events)):
        assert missing==[0 if i%37==12 else max(v-16,0) for i,v in enumerate(totals)]
    print("Sparse omitted edges / events",sum(missing_edges),sum(missing_events),
          "events on skipped steps (reference only)",sum(columns[6][12::37]))
    assert columns[8]==[max(i-63,0) for i in range(n)]
    if mode==5:
        assert min(columns[4])>180 and max(columns[5])==0
    else:
        assert min(columns[4])>250 and max(columns[5])>min(columns[5])>0
    assert max(columns[6])>=200 and min(columns[3][63::16])>0
    depth=[struct.unpack("<f",struct.pack("<I",x))[0] for x in columns[12]]
    print("Overlapping neighbors min/max",min(columns[13]),max(columns[13]),"peak penetration m",max(depth))
    assert all(0<=d<.05 for d in depth) and max(columns[13])<=216
    for column in columns[9:11]:
        vals=[struct.unpack("<f",struct.pack("<I",x))[0] for x in column]
        assert all(map(math.isfinite,vals))
        print("Observed range",min(vals),max(vals))
        assert max(vals)-min(vals)>.25
    errors=[struct.unpack("<f",struct.pack("<I",x))[0] for x in columns[14]]
    assert all(0<=d<.01 for d in errors)
    print("Anchor peak m",max(errors),"max asleep",max(columns[15]))
    if mode in (6,7) and n>=320:
        assert columns[15][239]==(216 if mode==6 else 0) and columns[15][319]==0
        print("Parked ticks 201–240 median single substep µs",statistics.median(columns[0][200:240:2])/1000,
              "asleep at park end / resume",columns[15][239],columns[15][319])
    return [v for i,v in enumerate(values) if i%16>=3]


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    modes=["default","two","eight","arms","stacks","filtered","park","awake"]
    cli.add_argument("--profile",choices=modes,default="default")
    cli.add_argument("--web",action="store_true")
    cli.add_argument("--ticks",type=int,default=1200)
    cli.add_argument("--folder",type=Path,default=Path(__file__).resolve().parents[3]/"backends/physics-rapier/target/endurance")
    args=cli.parse_args()
    assert 64<=args.ticks<=4096 and args.ticks%16==0
    folder=args.folder.resolve()
    mode=modes.index(args.profile)
    hosts=[native,browser] if args.web else [native]
    for host in hosts:
        values=inspect(host(folder,args.ticks,mode),args.ticks,mode)
        dump=struct.pack(f"<{len(values)}I",*values)
        (folder/(host.__name__+"-"+args.profile+".bin")).write_bytes(dump)
        if mode==0:
            legacy=[v for i,v in enumerate(values) if i%13<11]
            (folder/(host.__name__+".bin")).write_bytes(struct.pack(f"<{len(legacy)}I",*legacy))
    if args.web:
        def telemetry(host):
            return list(struct.iter_unpack("<6I2fIfIfI",(folder/(host+"-"+args.profile+".bin")).read_bytes()))
        native_rows,web_rows=telemetry("native"),telemetry("browser")
        assert len(native_rows)==len(web_rows)==args.ticks
        diffs=[]
        for a,b in zip(native_rows,web_rows):
            assert a[:6]==b[:6] and a[8]==b[8] and a[10]==b[10] and a[12]==b[12]
            diffs.append([abs(a[i]-b[i]) for i in (6,7,9,11)])
        print("Cross-host max height, angle, penetration, anchor error",list(map(max,zip(*diffs))))
        assert all(max(row)<1e-5 for row in diffs)
