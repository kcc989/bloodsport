"""Compare host observations with the native CLI, Chromium WASM and integer oracle."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from cli.timing_test import compare, fixture


def verify_timing(page,native):
    page.evaluate("""async()=>{
        const {attach,Kind}=await import("./host.js");
        const canvas=document.querySelector("canvas");
        canvas.blur();
        const {instance}=await WebAssembly.instantiateStreaming(fetch("./pulse.wasm"));
        window.timingApi=instance.exports;
        window.rows=[];
        let stalled=false, frame;
        const host=attach(canvas,e=>{
            if(![Kind.Down,Kind.Up,Kind.Blur,Kind.Focus,Kind.Resize].includes(e.kind))return;
            rows.push([Number(e.t_ns),e.kind,e.a,e.b,Number(host.nowNs())]);
            if(e.kind===Kind.Down && !stalled){
                stalled=true;
                const until=performance.now()+120;
                while(performance.now()<until){}
            }
        });
        function paint(){
            const now=Number(host.nowNs());
            rows.push([now,0,0,0,now]);
            frame=requestAnimationFrame(paint);
        }
        window.finishTiming=()=>{
            cancelAnimationFrame(frame);
            host();
            return rows;
        };
        canvas.style.width="312px";
        canvas.focus();
        paint();
    }""")
    page.keyboard.down("k")
    page.wait_for_timeout(200)
    # Simulated visibility events use the adapter's normal DOM listener.
    page.evaluate("""()=>{
        Object.defineProperty(document,"hidden",{value:true,configurable:true});
        document.dispatchEvent(new Event("visibilitychange"));
    }""")
    page.keyboard.up("k")
    page.wait_for_timeout(250)
    page.evaluate("""()=>{
        delete document.hidden;
        document.dispatchEvent(new Event("visibilitychange"));
    }""")
    page.keyboard.press("k")
    page.wait_for_timeout(150)
    page.locator("canvas").evaluate("canvas=>canvas.blur()")
    browser=page.evaluate("finishTiming()")

    def web(data,mode):
        return bytes(page.evaluate("""([trace,mode])=>{
            const api=timingApi, n=trace.length, cap=12368;
            const p=api.blood_alloc(n+cap,16);
            if(!p)throw Error("Allocation failed");
            try {
                new Uint8Array(api.memory.buffer,p,n).set(trace);
                const used=api.pulse_timing(p,n,mode,p+n,cap);
                if(!used)throw Error("Trace rejected");
                return Array.from(new Uint8Array(api.memory.buffer,p+n,used));
            }finally{api.blood_free(p,n+cap)}
        }""",[list(data),int(mode=="defer")]))

    fixture(web)
    for name,rows,width in [("X11",native,612),("Chromium",browser,312)]:
        assert any(tag==6 and a==width for _,tag,a,b,_ in rows),rows[:12]
        frames=[t for t,tag,_,_,_ in rows if not tag]
        intervals=[(b-a)/1e6 for a,b in zip(frames,frames[1:])]
        assert max(intervals)>=110
        for mode in ("skip","defer"):
            stats,delivered=compare(rows,mode,web)
            assert stats[4]==3 and stats[5]==0 and stats[7]>=1 and stats[8:]==(2,2),stats
            assert (stats[2] if mode=="skip" else stats[3])>=3
            # SDL may synthesize an Up just before Blur. Preserve its exact position.
            keys=[tag for _,tag,_,_,_ in rows if tag in (1,2)]
            assert keys in ([1,1,2],[1,2,1,2]) and [event[0] for event in delivered]==keys,delivered
            ages=[round(age/1e6,3) for _,_,age in delivered]
            print(name,mode,"frames",stats[0],"steps",stats[1],"skipped",stats[2],
                  "peak deferred",stats[3],"max batch",stats[4],"ages ms",ages,
                  "max frame gap ms",round(max(intervals),3))
