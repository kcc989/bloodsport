"""Check the presented image and an independent linear-light calibration."""
from statistics import median
import numpy as np
from PIL import Image


def half(a):
    return a.astype(np.float16).astype(np.float32)


def taps(src, size, offsets):
    h,w=src.shape[:2]
    rows,cols=size
    result=np.zeros((rows,cols,3),np.float32)
    for dx,dy,weight in offsets:
        x=np.clip((np.arange(cols)+.5)*w/cols-.5+dx,0,w-1)
        y=np.clip((np.arange(rows)+.5)*h/rows-.5+dy,0,h-1)
        i=x.astype(int)
        j=y.astype(int)
        fx=(x-i)[None,:,None]
        fy=(y-j)[:,None,None]
        for r,b in [(j,1-fy),((j+1).clip(max=h-1),fy)]:
            result+=weight*b*((1-fx)*src[r[:,None],i]+fx*src[r[:,None],(i+1).clip(max=w-1)])
    return result/sum(v for _,_,v in offsets)


def calibration():
    scene=np.empty((361,641,3),np.float32)
    scene[:]=[.125,.25,.5]
    scene[:,:160]=[1,.5,.25]
    scene[180,320]=[48,8,2]
    scene[-1,-1]=[0,4,32]
    glow=filter_reference(scene,3)
    for gain in [.45,0]:
        c=scene+gain*glow
        t=c/(1+c)
        yield np.rint(255*np.where(t<=.0031308,12.92*t,1.055*t**(1/2.4)-.055))


def filter_reference(scene,levels):
    h,w=scene.shape[:2]
    peak=scene.max(axis=2,keepdims=True)
    bright=scene*np.maximum(peak-1,np.clip(peak-.5,0,1)**2/2)/np.maximum(peak,1e-5)
    wide=np.pad(bright,((0,h%2),(0,w%2),(0,0)),mode="edge")
    layer=half(wide.reshape((h+1)//2,2,(w+1)//2,2,3).mean(axis=(1,3)))
    layers=[layer]
    diagonals=[(-1,1),(-1,-1),(1,1),(1,-1)]
    for _ in range(levels-1):
        size=tuple((n+1)//2 for n in layer.shape[:2])
        layer=half(taps(layer,size,[(0,0,4)]+[(x,y,1) for x,y in diagonals]))
        layers.append(layer)
    for detail in layers[-2::-1]:
        blurred=taps(layer,detail.shape[:2],[(x/2,y/2,2) for x,y in diagonals]+
                     [(0,1,1),(0,-1,1),(1,0,1),(-1,0,1)])
        layer=half(.29*detail+.71*blurred)
    return taps(layer,scene.shape[:2],[(0,0,1)])


def verify(page,out,url):
    page.goto(url+"orbit.html?measure")
    page.wait_for_function("!!window.timings",timeout=30000)
    print("orbit ms",{k:median(v) for k,v in page.evaluate("timings").items()})
    def change(selector,value):
        page.locator(selector).evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'));}",value)
    frames=[]
    for i in range(1,7):
        if i in (2,5): change("#gain",0)
        if i==3:
            change("#gain",45)
            change("#ev",40)
        if i==4:
            change("#ev",100)
            page.locator("#chart").click()
        if i==6: page.locator("#reset").click()
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        page.locator("canvas").screenshot(path=out/f"orbit-{i}.png")
        web=np.array(Image.open(out/f"orbit-{i}.png").convert("RGB"),dtype=int)
        native=np.fromfile(out/f"orbit-{i}.rgba",np.uint8).reshape(361,641,4)[:,:,:3]
        delta=np.abs(native-web)
        print("orbit",i,"max",delta.max(),"mean",delta.mean())
        assert delta.max()<=1
        frames.append(web)
    assert np.array_equal(frames[0],frames[-1])
    assert frames[2].mean()<frames[1].mean()
    diff=(frames[0]-frames[1]).max(axis=2)
    print("bloom changed",np.count_nonzero(diff),"pixels, max",diff.max())
    assert np.count_nonzero(diff)>20000 and diff.max()>60
    for actual,expected in zip(frames[3:5],calibration()):
        delta=np.abs(actual-expected)
        print("oracle max",delta.max(),"mean",delta.mean())
        assert delta.max()<=1 and delta.mean()<.01
    stats=page.evaluate("""()=>{
        dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
        return window.stats;
    }""")
    assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==6,stats
    assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==2,stats
