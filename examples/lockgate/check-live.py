from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import shutil
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("""async ()=>{
      window.live=await import('./live.mjs');
      const reference=async file=>new Float32Array(await (await fetch(file)).arrayBuffer());
      const motion=await reference('native.bin'),referencePCM=await reference('scripted.pcm');
      window.errors={pcm:0,trace:0,blocks:0};
      live.observe((tick,block,pose)=>{
        for(let i=0;i<block.length;i++)errors.pcm=Math.max(errors.pcm,Math.abs(block[i]-referencePCM[1920*tick+i]));
        for(let i=0;i<pose.length;i++)errors.trace=Math.max(errors.trace,Math.abs(pose[i]-motion[20*tick+i]));
        errors.blocks++;
      });
    }""")
    page.click("#start")
    page.wait_for_function("live.last?.closed",timeout=45000)
    result=page.evaluate("({...live.last,...errors})")
    print(result,flush=True)
    assert result["blocks"]==1000 and 3840<=result["peak"]<=7680 and result["consumed"]==960000
    assert result["warmBytes"]==result["endBytes"] and result["pending"]==0
    assert result["trace"]<1e-4 and result["pcm"]<1e-5 and result["metrics"][6:8]==[4,4]
    page.evaluate("""()=>{
        window.contacts=0;window.furthest=0;
        live.observe((tick,pcm,pose)=>{
          if(tick===50){
            // Inject producer starvation while the actual worklet continues.
            const until=performance.now()+250;
            while(performance.now()<until){}
          }
          for(let i=0;i<20;i+=5){
            contacts+=pose[i+4];
            furthest=Math.max(furthest,pose[i]);
          }
        });
    }""")
    page.select_option("#depth","2")
    page.click("#start")
    page.wait_for_function("live.last.ticks>6")
    page.locator("#ear").press("End")
    page.locator("#shade").press("End")
    page.check("#flip")
    page.click("#gate")
    page.wait_for_function("live.last.controls.join()==='24,-1,1,1'")
    page.wait_for_function("live.last.ticks>300")
    page.click("#stop")
    page.wait_for_function("live.last.closed")
    result=page.evaluate("live.last")
    print(result)
    assert result["underruns"]>0 and 2<result["maxTarget"]<=8 and result["peak"]<=7680
    assert result["resumed"]>0 and result["longestGapFrames"]<=result["underruns"]
    assert result["peakQueuedMs"]<=160 and result["longestGapMs"]>0
    assert result["stopped"] and result["opens"]<100 and result["ticks"]<1000
    assert page.evaluate("contacts===0 && furthest>11")
    assert result["consumed"]+result["discarded"]==960*result["ticks"] and not result["pending"]
    assert result["lastDiscardFrames"]==result["discarded"]
    if result["discarded"]:
        assert result["lastDiscardAt"]==result["consumed"]
    assert result["gaps"]==result["resumed"]+result["cancelled"]
    # A new session must not inherit any queued tail or prior counters.
    page.evaluate("live.observe(null)")
    page.click("#start")
    page.wait_for_function("live.last.ticks>8")
    page.click("#stop")
    page.wait_for_function("live.last.closed")
    restarted=page.evaluate("live.last")
    assert restarted["stopped"] and restarted["consumed"]>0
    assert restarted["consumed"]+restarted["discarded"]==960*restarted["ticks"]
    assert not restarted["pending"] and restarted["discarded"]<=restarted["peak"]
    assert not errors,errors
    browser.close()
    server.shutdown()
