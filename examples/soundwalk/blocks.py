"""Check the actual worklet against native Blood, including an odd final block."""
import ctypes as c
from render import root


def check_blocks(page):
    n = 128*256 + 37
    result = page.evaluate("""async n=>{
      const ctx=new OfflineAudioContext(2,n,48000);
      const source=Float32Array.from({length:n*2},(_,i)=>((i*311)%1024-512)/2048);
      const changes=[
        {at:0,...parameters(data.scenes[0].points,[5,6])},
        {at:4096,...parameters(data.scenes[2].points,[10,3])},
        {at:16384,...parameters([...data.scenes[1].points].reverse(),[0,8])}
      ];
      changes[1].config[8]=1;
      changes[2].config[8]=.25;
      const node=await processor(ctx,changes[0],0,changes.slice(1),new Uint8Array(source.buffer));
      node.connect(ctx.destination);
      const start=performance.now();
      const audio=await ctx.startRendering();
      const elapsed=performance.now()-start;
      const pcm=new Float32Array(n*2);
      for(let c=0;c<2;c++){
        const channel=audio.getChannelData(c);
        for(let i=0;i<n;i++)pcm[2*i+c]=channel[i];
      }
      return {changes,elapsed,words:Array.from(new Uint32Array(pcm.buffer))};
    }""", n)
    lib = c.CDLL(str(root / "target/soundwalk.so"))
    fp = c.POINTER(c.c_float)
    lib.bs_walk_open.restype = c.c_uint64
    lib.bs_walk_close.argtypes = [c.c_uint64]
    lib.bs_walk_close.restype = None
    step = lib.bs_walk_step
    step.argtypes = [c.c_uint64,fp,c.c_size_t,fp,c.c_size_t,fp,c.c_size_t,c.c_uint32,fp,c.c_size_t]
    handle = lib.bs_walk_open()
    assert handle
    dry = (c.c_float*(2*n))(*[((i*311)%1024-512)/2048 for i in range(2*n)])
    out = (c.c_float*256)()
    changes = {s["at"]: s for s in result["changes"]}
    expected = []
    try:
        for at in range(0,n,128):
            if at in changes:
                cfg = (c.c_float*9)(*changes[at]["config"])
                route = (c.c_float*65)(*changes[at]["route"])
            count = step(handle,dry,len(dry),cfg,9,route,65,at,out,256)
            assert count == min(n-at,128)
            expected.extend(c.cast(out,c.POINTER(c.c_uint32))[:2*count])
    finally:
        lib.bs_walk_close(handle)
    assert not step(handle,dry,len(dry),cfg,9,route,65,0,out,256)
    actual = result["words"]
    assert actual == expected, sum(a!=b for a,b in zip(actual,expected))
    print(f"{2*n} identical float words in {result['elapsed']:.2f} ms of offline rendering")
    page.get_by_text("Play live").click()
    page.wait_for_function("live?.node && !$('live').disabled", timeout=5000)
    page.evaluate("window.previousURL=audio.src")
    page.locator("svg").click(position={"x":100,"y":60})
    page.locator("#occlusion").focus()
    page.keyboard.press("End")
    assert page.evaluate("$('occlusion').valueAsNumber===1")
    page.get_by_role("button",name="Direct").click()
    page.get_by_label("Reverse route").uncheck()
    page.wait_for_function("live && !live.busy && !live.next && live.at>192000", timeout=5000)
    assert page.evaluate("audio.src===previousURL && $('status').textContent.includes('Live edit')")
    page.evaluate("window.stoppedContext=live.context")
    page.get_by_text("Stop live").click()
    page.wait_for_function("!live && !$('live').disabled",timeout=5000)

    # Stop releases the context. Restart near the end and allow the final
    # short block to finish naturally, then replay from the beginning.
    page.wait_for_function("stoppedContext.state==='closed' && audio.readyState>=2")
    page.evaluate("audio.currentTime=audio.duration-.75")
    page.wait_for_function("!audio.seeking && audio.currentTime>7")
    page.get_by_text("Play live").click()
    page.wait_for_function("live?.node && !$('live').disabled", timeout=5000)
    assert page.evaluate("window.endingContext=live.context; endingContext!==stoppedContext")
    page.wait_for_function("""!live && endingContext.state==='closed' && audio.readyState>=2 &&
        audio.currentTime===0 && $('status').textContent.endsWith('end')""", timeout=5000)
    page.get_by_text("Play live").click()
    page.wait_for_function("live?.node && !$('live').disabled", timeout=5000)
    assert page.evaluate("window.replayedContext=live.context; replayedContext!==endingContext && live.at===0")
    page.get_by_text("Stop live").click()
    page.wait_for_function("!live && replayedContext.state==='closed' && !audio.hidden && !$('save').hidden")
    print("Live stop, natural end, fresh contexts and replay passed")
