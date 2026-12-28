"""Compare a moving sequence, disocclusions, cut and resize against native captures."""
from statistics import median
import numpy as np
from PIL import Image
from span_test import linear,rmse


def raw(out,scale,mode,frame,name="transit"):
    path=out/f"{name}-{scale}-{mode}-{frame}.rgba"
    return np.fromfile(path,np.uint8).reshape(192*scale,320*scale,4)[:,:,:3]


def metrics(out,scale):
    # Mode order is raw jitter, guarded history, unchecked history,
    # 16-sample reference, unjittered point sample.
    h,w=192*scale,320*scale
    y,x=np.indices((h,w))
    X=(x+.5)*2/scale
    Y=(y+.5)*2/scale
    for cut in (0,8):
        errors=[]
        ghost=[]
        shimmer=[]
        for k in range(8):
            a=np.stack([linear(raw(out,scale,m,cut+k)).astype(np.float32) for m in range(5)])
            if k==0:
                assert np.array_equal(a[0],a[1]) and np.array_equal(a[0],a[2])
            else:
                world=X+(k*2/scale if not cut else -78+k/scale)
                dx=world-(206+14*k)
                dy=Y-(232-.092*world)+27
                # Interior of the previous car, safely outside the current
                # silhouette even accounting for subpixel sample offsets.
                region=(dx> -54)&(dx< -49)&(abs(dy)<9)
                assert region.any()
                errors.append([rmse(v,a[3]) for v in a])
                ghost.append([rmse(v[region],a[0][region]) for v in a])
                # Warp the previous error into today's top third, where
                # only the camera moves. Ignore the uncovered right column.
                residual=a[:,:h//3]-a[3,:h//3]
                warped=previous[:,:,1:]
                if cut: warped=(warped+previous[:,:,:-1])*.5
                shimmer.append([rmse(u[:,:-1],v) for u,v in zip(residual,warped)])
            previous=a[:,:h//3]-a[3,:h//3]
        error,stale,flicker=[np.mean(x,axis=0) for x in (errors,ghost,shimmer)]
        print("transit",scale,cut,"error",error,"ghost",stale,"shimmer",flicker)
        assert error[1]<error[4] and error[1]<.65*error[0]
        assert stale[1]==0 and stale[2]>.15
        assert flicker[1]<.5*flicker[0]


def verify(page,out,url):
    for scale in (1,2): metrics(out,scale)
    sequence(page,out,url,"transit",17,12,6)
    import flight_test
    for scale in (1,2): flight_test.metrics(out,scale)
    sequence(page,out,url,"flight",27,15,15)


def sequence(page,out,url,name,handles,textures,buffers):
    page.goto(url+"transit.html?measure"+("&flight" if name=="flight" else ""))
    page.wait_for_function("!!window.timings",timeout=60000)
    print(name,"ms",list(map(median,page.evaluate("timings"))))
    def capture(scale,mode,frame):
        page.get_by_text(f"Frame {frame} · {320*scale} px · {handles} resources",exact=True).wait_for(timeout=8000)
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        file=out/f"{name}-{scale}-{mode}-{frame}.png"
        page.locator("canvas").screenshot(path=file)
        web=np.array(Image.open(file).convert("RGB"),dtype=int)
        delta=np.abs(web-raw(out,scale,mode,frame,name))
        print(name,"hosts",scale,mode,frame,delta.max(),delta.mean())
        assert delta.max()<=1 and delta.mean()<.01
    for mode in (1,2,0,3,4):
        if mode!=1: page.locator("#mode").select_option(str(mode))
        for frame in range(16):
            if frame: page.locator("#step").click()
            if mode==1 or frame in (7,15) or (name=="flight" and mode==3): capture(2,mode,frame)
    page.locator("#mode").select_option("1")
    for _ in range(7): page.locator("#step").click()
    page.locator("#reset").click()
    capture(2,0,7)
    page.locator("#size").click()
    capture(1,0,7)
    page.locator("#restart").click()
    for _ in range(7): page.locator("#step").click()
    capture(1,1,7)
    page.locator("#size").click()
    capture(2,0,7)
    stats=page.evaluate("""()=>{
        dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
        return window.stats;
    }""")
    assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==textures,stats
    assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==buffers,stats
