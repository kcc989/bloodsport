"""Compare a spatial filter with supersampled linear radiance and analytic stripes."""
from statistics import median
import numpy as np
from PIL import Image


def linear(rgb):
    c=rgb/255.
    return np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)


def rmse(a,b):
    return np.sqrt(np.mean((a-b)**2))


def chart_reference():
    # Independent box integration at 256 locations per pixel. The tile
    # repeats every 24 rows, with integer boundaries between slope bands.
    x=np.arange(640)
    slope=np.array([0,1,3,5,7])[x//128]/8
    y=np.arange(24)[:,None]
    total=np.zeros((4,24,640))
    widths=np.array([1,2.5,9,4])[:,None,None]
    for dx in (np.arange(16)+.5)/16:
        intercept=slope*(x%128+dx)
        for dy in (np.arange(16)+.5)/16:
            total+=((y+dy-intercept)%24)<widths
    total[:3]=.008+.972*total[:3]/256
    total[3]=.50+.04*total[3]/256
    return np.tile(total,(1,4,1)).reshape(384,640)


def measure(chart,frames):
    raw,aa,zero,high,soft,sharp,ss=linear(np.stack(frames))
    assert np.array_equal(raw,zero) and np.array_equal(raw,high)
    errors=[rmse(a,ss) for a in (raw,aa,soft,sharp)]
    print("span linear RGB",chart,errors)
    assert errors[1]<.9*errors[0] and not np.array_equal(soft,sharp)
    if not chart: return
    ref=chart_reference()
    assert rmse(ss[:,:,0],ref)<.012
    assert np.array_equal(raw[:,0:126],aa[:,0:126])
    assert np.array_equal(raw[290:],aa[290:])
    for i in range(3):
        rows=slice(i*96+3,(i+1)*96-3)
        region=ref[rows,132:-3]
        variants=[a[rows,132:-3,0] for a in (raw,aa,soft,sharp)]
        values=[rmse(a,region) for a in variants]
        print("span chart",i,values)
        assert values[1]<.75*values[0]
        if i==0:
            peaks=[a[variants[0]>.9].mean() for a in variants]
            print("span thin peaks",peaks,"means",[a.mean() for a in variants],"ref",region.mean())
            assert peaks[2]<peaks[1]<peaks[3] and peaks[1]>.70


def verify(page,out,url):
    page.goto(url+"span.html?measure")
    page.wait_for_function("!!window.timings",timeout=30000)
    print("span ms",list(map(median,page.evaluate("timings"))))
    def change(selector,value):
        page.locator(selector).evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'));}",value)
    for chart in range(2):
        frames=[]
        for i in range(7):
            if i==0:
                page.locator("#reset").click()
                page.locator("#mode").select_option("0")
                page.locator("#scene").select_option(str(chart))
            if i==1: page.locator("#mode").select_option("1")
            if i==2: change("#strength",0)
            if i==3:
                change("#strength",100)
                change("#threshold",100)
            if i==4:
                change("#threshold",3)
                change("#preserve",0)
            if i==5: change("#preserve",100)
            if i==6: page.locator("#mode").select_option("2")
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
            stem=out/f"span-{chart}-{i}"
            page.locator("canvas").screenshot(path=stem.with_suffix(".png"))
            web=np.array(Image.open(stem.with_suffix(".png")).convert("RGB"),dtype=int)
            native=np.fromfile(stem.with_suffix(".rgba"),np.uint8).reshape(384,640,4)[:,:,:3]
            diff=np.abs(web-native)
            print("span hosts",chart,i,diff.max(),diff.mean())
            assert diff.max()<=1 and diff.mean()<.01
            frames.append(web)
        measure(chart,frames)
    stats=page.evaluate("""()=>{
        dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
        return window.stats;
    }""")
    assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==2,stats
    assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==2,stats
