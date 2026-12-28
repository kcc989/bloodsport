"""Verify both sides of the caller-owned linear attachment."""
from statistics import median
import numpy as np
from PIL import Image
from orbit_test import filter_reference,half


def verify(page,out,url):
    frames=[]
    for level in (1,2,3):
        page.goto(url+f"glow.html?measure&levels={level}")
        page.wait_for_function("!!window.timings",timeout=30000)
        print("glow ms",level,median(page.evaluate("timings")))
        def change(selector,value):
            page.locator(selector).evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'));}",value)
        for i in range(4):
            if i==1: change("#ev",50)
            if i==2:
                change("#ev",100)
                change("#gain",0)
            if i==3:
                change("#gain",55)
                change("#time",1550)
            stem=out/f"glow-{level}-{i}"
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
            page.locator("canvas").screenshot(path=stem.with_suffix(".png"))
            web=np.array(Image.open(stem.with_suffix(".png")).convert("RGBA"),dtype=int)
            native=np.fromfile(stem.with_suffix(".rgba"),np.uint8).reshape(320,512,4)
            diff=np.abs(web-native)
            print("frame",level,i,"max",diff.max(),"mean",diff.mean())
            assert diff.max()<=1
            with page.expect_download() as event:
                page.locator("#save").click()
            raw=event.value.path().read_bytes()
            assert raw==stem.with_suffix(".pairs").read_bytes()
            pairs=np.frombuffer(raw,"<f2").reshape(320,512,2,4).astype(np.float32)
            assert np.isfinite(pairs).all() and (pairs[:,:,:,3]==1).all()
            source=pairs[:,:,0,:3]
            result=pairs[:,:,1,:3]
            if i in (0,3):
                expected=half(source+.55*filter_reference(source,level))
                err=np.abs(expected-result)
                print("HDR",level,i,"peak",result.max(),"error",err.max(),err.mean())
                assert result.max()>10 and err.max()<.025 and err.mean()<.001
            if i==0:
                original=result
                frames.append(web)
            if i==1: assert np.array_equal(original,result*2)
            if i==2: assert np.array_equal(source,result)
            if i==3: assert not np.array_equal(original,result)
        stats=page.evaluate("""()=>{
            dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
            return window.stats;
        }""")
        assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==3+2*level,stats
        assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==14,stats
    for i in (0,1):
        diff=np.abs(frames[i][:,:,:3]-frames[2][:,:,:3])
        print("difference to three levels",i+1,diff.max(),diff.mean(),(diff.max(axis=2)>8).sum())
        assert diff.max()>8
