"""Reconstruct visible contours from the original framebuffer and device depth."""
from statistics import median
import numpy as np
from PIL import Image


def response(z,radius):
    edge=np.zeros_like(z)
    for dx,dy in [(1,0),(0,1),(1,1),(1,-1)]:
        reach=round(radius/np.sqrt(dx*dx+dy*dy))
        for k in range(1,reach+1):
            x,y=k*dx,k*dy
            part=np.s_[abs(y):len(z)-abs(y),x:z.shape[1]-x]
            a=np.roll(z,(y,x),axis=(0,1))
            b=np.roll(z,(-y,-x),axis=(0,1))
            edge[part]=np.maximum(edge[part],((a-z)+(b-z))[part])
    return edge


def reference(source,radius,mode):
    c=source[:,:,:3]
    edge=response(source[:,:,3],radius)
    u=np.clip((edge-.006)/.012,0,1)
    if mode==3:
        opacity=(response(-source[:,:,3],radius)>.006).astype(np.float32)
    else:
        opacity=[0,1,.8][mode]*u*u*(3-2*u)
    ink=np.array([1,.82,.42] if mode==2 else [.008,.014,.039],np.float32)
    color=(c+(ink-c)*opacity[:,:,None]).astype(np.float16).astype(np.float32)
    color=np.clip(color,0,1)
    return np.rint(255*np.where(color<=.0031308,12.92*color,1.055*color**(1/2.4)-.055))


def verify(page,out,url):
    yy,xx=np.indices((16,24))
    ramp=(xx+yy)/64
    for r in range(1,5):
        assert not response(ramp,r).any()
        step=np.where(xx<12,.25,.75)
        assert np.array_equal(response(step,r)>0,(xx>=12-r)&(xx<12))
    page.goto(url+"ink.html?measure")
    page.wait_for_function("!!window.timings",timeout=60000)
    print("ink ms",list(map(median,page.evaluate("timings"))))
    def change(selector,value):
        page.locator(selector).evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'));}",value)
    frames=[]
    for i,(angle,radius,mode) in enumerate([(32,2,1),(32,2,0),(32,1,1),(32,4,1),(32,4,2),(65,4,2),(32,2,1),(32,2,3)]):
        if i==6: page.locator("#reset").click()
        elif i:
            if i==5: change("#angle",angle)
            else:
                change("#radius",radius)
                page.locator("#mode").select_option(str(mode))
        page.get_by_text(f"{angle}° · {radius} px · 12 resources",exact=True).wait_for()
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        page.locator("canvas").screenshot(path=out/f"ink-{i}.png")
        web=np.array(Image.open(out/f"ink-{i}.png").convert("RGB"),dtype=int)
        native=np.fromfile(out/f"ink-{i}.rgba",np.uint8).reshape(384,640,4)[:,:,:3]
        source=np.fromfile(out/f"ink-{5 if i==5 else 0}.input","<f4").reshape(384,640,4)
        expected=reference(source,radius,mode)
        diff=np.abs(web-native)
        err=np.abs(native-expected)
        print("ink",i,"hosts",diff.max(),diff.mean(),"CPU",err.max(),err.mean())
        assert diff.max()<=1 and err.max()<=1 and err.mean()<.02
        frames.append(web)
    assert np.array_equal(frames[0],frames[6])
    counts=[np.count_nonzero(np.abs(frames[i]-frames[1]).max(axis=2)>8) for i in (2,0,3)]
    print("ink coverage",counts)
    assert 0<counts[0]<counts[1]<counts[2]
    assert not np.array_equal(frames[4],frames[5])
    assert not np.array_equal(frames[0],frames[7])
    stats=page.evaluate("""()=>{
        dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
        return window.stats;
    }""")
    assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==3,stats
    assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==3,stats
