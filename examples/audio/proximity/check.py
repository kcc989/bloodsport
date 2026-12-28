"""Compare native Blood, browser WASM and offline AudioWorklet samples."""
import ctypes as c
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from random import Random
import math
import shutil
from playwright.sync_api import sync_playwright

root=Path.cwd()
mix=c.CDLL(str(root/"mix.so")).proximity_mix
mix.argtypes=[c.c_void_p,c.c_size_t]*3+[c.c_float]+[c.c_void_p,c.c_size_t]*2
mix.restype=c.c_bool
positions=[(2*i-7,1) for i in range(8)]
ears=[(-8+.375*i,0) if i<48 else (40,0) for i in range(64)]
rng=Random(17)
def pairs(values):
    return (c.c_float*(2*len(values)))(*(v for point in values for v in point))
inputs=[pairs(positions),pairs(ears),(c.c_float*8192)(*(rng.uniform(-.2,.2) for _ in range(8192)))]
samples=(c.c_float*16384)()
mask=(c.c_uint32*64)()
args=[v for a in inputs for v in (a,len(a))]
def render(wet):
    if not mix(*args,wet,samples,len(samples),mask,len(mask)):
        raise RuntimeError("mix failed")
    return list(samples)
dry=render(0)
wet=render(.35)
assert all(math.isfinite(x) and abs(x)<=1 for x in wet)
for i,(x,z) in enumerate(ears):
    ranked=sorted(((x-a)**2+(z-b)**2,j) for j,(a,b) in enumerate(positions))
    assert mask[i]==sum(1<<j for d,j in ranked[:2] if d<=9)
assert max(map(abs,wet[49*256:]))>.001 and max(map(abs,dry[49*256:]))<1e-5
for name,data in zip(["positions","ears","input","mask","wet"],[*inputs,mask,samples]):
    (root/name).write_bytes(bytes(data))

with ThreadingHTTPServer(("127.0.0.1",0),SimpleHTTPRequestHandler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    result=page.evaluate("""async()=>{
      const {openStream}=await import("./sdk/backends/audio-web/output.mjs");
      const bytes=async name=>(await fetch(name)).arrayBuffer();
      const {instance,module}=await WebAssembly.instantiate(await bytes("mix.wasm"));
      if(WebAssembly.Module.imports(module).length)throw Error("unexpected host imports");
      const api=instance.exports;
      api.__wasm_call_ctors?.();
      const put=async name=>{
        const v=new Uint8Array(await bytes(name)),ptr=api.blood_alloc(v.length,16);
        new Uint8Array(api.memory.buffer,ptr,v.length).set(v);
        return ptr;
      };
      const pos=await put("positions"),ear=await put("ears"),signal=await put("input");
      const pcm=api.blood_alloc(65536,16),selected=api.blood_alloc(256,16);
      if(!api.proximity_mix(pos,16,ear,128,signal,8192,.35,pcm,16384,selected,64))
        throw Error("WASM mix failed");
      const actual=new Float32Array(api.memory.buffer,pcm,16384);
      const mask=new Uint32Array(await bytes("mask")),ref=new Float32Array(await bytes("wet"));
      if(!new Uint32Array(api.memory.buffer,selected,64).every((m,i)=>m===mask[i]))
        throw Error("different nearest slots");
      async function render(gap){
        const ctx=new OfflineAudioContext(2,8192+gap+256,48000);
        const q=await openStream(ctx,512);
        try{
          const fill=first=>{
            if(q.refill(512,128)!==4)throw Error("expected empty queue");
            for(let k=first;k<first+4;k++){
              if(!q.push(actual.subarray(k*256,k*256+256),k===63))throw Error("submission");
            }
            if(q.push(actual.subarray(0,256)))throw Error("overfill");
          };
          fill(0);
          if(!q.start(0)||!await q.sync())throw Error("priming");
          // Suspend just inside the preceding quantum so rounding lands on the boundary.
          const stops=Array.from({length:16},(_,i)=>ctx.suspend(((i+1)*512+gap-.5)/48000));
          const render=ctx.startRendering();
          for(let i=1;i<=16;i++){
            await stops[i-1];
            if(!await q.sync())throw Error("drain fence");
            const s=q.stats(),h=q.health();
            if(s.consumed!==i*512||s.pending||s.underruns!==gap||s.discarded||
               h.gaps!==Number(gap>0)||h.resumed!==Number(gap>0&&i>1)||
               h.openGapFrames!==(i===1?gap:0)||h.longestGapFrames!==gap||
               Math.abs(h.peakQueuedMs-512/48)>1e-6||h.queuedMs!==0)
              throw Error(JSON.stringify({i,s,h}));
            if(i<16){
              fill(i*4);
              if(!await q.sync())throw Error("refill fence");
            }
            await ctx.resume();
          }
          const out=await render;
          let maximum=0;
          for(let c=0;c<2;c++){
            const channel=out.getChannelData(c);
            for(let i=0;i<channel.length;i++){
              const src=i<512?i:i-gap;
              const expected=(i>=512&&i<512+gap)||src>=8192?0:ref[2*src+c];
              maximum=Math.max(maximum,Math.abs(expected-channel[i]));
            }
          }
          return maximum;
        }finally{q.close()}
      }
      return [await render(0),await render(128)];
    }""")
    assert max(result)<1e-6
    print("64 masks, 8192 stereo frames, maximum differences with 0/128 missed frames",result)
    browser.close()
    server.shutdown()
