"""Compare native float output, WASM and the interactive queue through Chromium."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import shutil
import os
import subprocess
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/yard"
subprocess.run(["./yard"],cwd=folder,env={**os.environ,"SDL_AUDIODRIVER":"dummy"},check=True)
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    metrics=page.evaluate("""async ()=>{
      const {openStream}=await import("./output.mjs");
      const ref=new Float32Array(await (await fetch("yard.wav")).arrayBuffer(),44);
      const {instance}=await WebAssembly.instantiateStreaming(fetch("yard.wasm"));
      const api=instance.exports;
      api.__wasm_call_ctors?.();
      const h=api.yard_open(),ptr=api.blood_alloc(4096,16);
      const ctx=new OfflineAudioContext(2,256*512,48000);
      const stream=await openStream(ctx,256*512);
      const pcm=new Float32Array(api.memory.buffer,ptr,1024);
      let ms=0;
      try{
        for(let i=0;i<256;i++){
          const t=performance.now();
          if(!api.yard_mix(h,i,0,.25,ptr,1024))throw Error("mix");
          ms+=performance.now()-t;
          if(!stream.push(pcm))throw Error("submit");
        }
        if(!stream.start(0)||!await stream.sync())throw Error("start");
        const rendered=await ctx.startRendering();
        let max=0;
        for(let c=0;c<2;c++){
          const channel=rendered.getChannelData(c);
          for(let j=0;j<channel.length;j++)max=Math.max(max,Math.abs(channel[j]-ref[2*j+c]));
        }
        if(!api.yard_reset(h)||!api.yard_mix(h,0,0,.25,ptr,1024)||pcm.some((v,i)=>v!==ref[i]))
          throw Error("tail survived reset");
        return {max,meanUs:ms*1000/256};
      }finally{
        stream.close();api.yard_close(h);
        if(api.yard_reset(h)||api.yard_mix(h,0,0,.25,ptr,1024))throw Error("stale handle");
        api.blood_free(ptr,4096);
      }
    }""")
    assert metrics["max"]==0,metrics
    print(metrics)
    for _ in range(2):
        page.locator("#play").click()
        page.wait_for_function("parseInt(document.querySelector('output').textContent)>8192",timeout=5000)
        page.locator("#wet").focus()
        page.keyboard.press("ArrowRight")
        page.locator("#restart").click()
        page.wait_for_function("Number(document.querySelector('output').textContent.split(' · ')[1]?.split(' ')[0])>0",timeout=5000)
        print(page.locator("output").inner_text())
        page.locator("#stop").click()
        page.wait_for_function("!document.querySelector('#play').disabled",timeout=5000)
    assert not errors,errors
    browser.close()
    server.shutdown()
