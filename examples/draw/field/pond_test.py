"""Check visible selection, nearest-boundary depth and actual canvas picks."""
from statistics import median
import numpy as np
from PIL import Image


def mask(ids,selected,radius):
    marked=ids==selected
    edge=np.zeros_like(marked)
    blocked=np.zeros_like(marked)
    if not selected: return edge,blocked
    # The application writes a distinct, constant depth per layer.
    order=[*range(16,22),0x120201,0x340101,0x120101,0]
    assert set(np.unique(ids))<=set(order)
    z=np.empty_like(ids)
    for i,value in enumerate(order): z[ids==value]=i
    yy,xx=np.indices(ids.shape)
    for x,y in [(1,0),(0,1),(1,1),(1,-1),(-1,0),(0,-1),(-1,-1),(-1,1)]:
        live=marked.copy()
        for k in range(1,1+round(radius/np.hypot(x,y))):
            a=xx+k*x
            b=yy+k*y
            live&=(a>=0)&(b>=0)&(a<ids.shape[1])&(b<ids.shape[0])
            other=np.roll(z,(-k*y,-k*x),axis=(0,1))
            edge|=live&(other>z)
            blocked|=live&(other<z)
            live&=other==z
    return edge,blocked&~edge


def reference(source,edge,navy):
    rgb=source[:,:,:3].astype(np.float32)/255
    ink=np.array([0,.012,.051] if navy else [1,.81,.16],np.float32)
    rgb[edge]+= (ink-rgb[edge])*(.86 if navy else 1)
    c=rgb.astype(np.float16).astype(np.float32)
    return np.rint(255*np.where(c<=.0031308,12.92*c,1.055*c**(1/2.4)-.055))


def verify(page,out,url):
    for w in (320,640):
        h=w*3//5
        page.goto(url+"pond.html?measure"+("&small" if w==320 else ""))
        page.wait_for_function("!!window.timings",timeout=30000)
        print("pond ms",w,median(page.evaluate("timings")))
        canvas=page.locator("canvas")
        frames=[]
        edges=[]
        def raw(i,ext):
            return np.fromfile(out/f"pond-{w}-{i}.{ext}",np.uint8).reshape(h,w,4)
        def width(r):
            page.locator("#radius").evaluate("(e,r)=>{e.value=r;e.dispatchEvent(new Event('input'));}",r)
        def pick(x,y):
            canvas.click(position={"x":x*w//640,"y":y*w//640})
        for i,(selected,r) in enumerate([(0x120101,3),(0,3),(0x120101,1),(0x120201,4),
                                          (0x340101,4),(0x120101,3),(0,3),(0x120101,3)]):
            if i==1: pick(320,40)
            if i==2: width(1);pick(258,163)
            if i==3: width(4);pick(376,269)
            if i==4:
                page.locator("#theme").select_option("1")
                pick(448,101)
            if i==5:
                page.locator("#reset").click()
                page.locator("#cross").click()
            if i==6: page.locator("#clear").click()
            if i==7: page.locator("#reset").click()
            label=f"{selected:06x}" if selected else "none"
            page.get_by_text(f"ID {label} · {r} px · 12 resources",exact=True).wait_for(timeout=5000)
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
            path=out/f"pond-{w}-{i}.png"
            canvas.screenshot(path=path)
            web=np.array(Image.open(path).convert("RGB"),dtype=int)
            native=raw(i,"rgba")[:,:,:3]
            pose=5 if i in (5,6) else 0
            ids=raw(pose,"ids").astype(int)
            ids=ids[:,:,0]+256*ids[:,:,1]+65536*ids[:,:,2]
            edge,blocked=mask(ids,selected,r)
            expected=reference(raw(pose,"source"),edge,i==4)
            err=np.abs(expected-native)
            diff=np.abs(web-native)
            print("pond",w,i,"hosts",diff.max(),"cpu",err.max(),err.mean(),"edge",edge.sum(),"blocked",blocked.sum())
            assert diff.max()<=1 and err.max()<=1 and err.mean()<.05
            if selected: assert edge.any()
            if i==5:
                assert blocked.sum()>30
                pick(376,269)
                page.get_by_text("ID 120201 · 3 px · 12 resources",exact=True).wait_for(timeout=5000)
            frames.append(web)
            edges.append(edge)
        assert np.array_equal(frames[0],frames[7])
        assert edges[2].sum()<edges[0].sum()
        for i in (0,2,3,4,5):
            visible=np.any(frames[i]!=frames[6 if i==5 else 1],axis=2)
            assert np.array_equal(visible,edges[i]),(i,np.count_nonzero(visible!=edges[i]))
        stats=page.evaluate("""()=>{
            dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
            return window.stats;
        }""")
        assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==4,stats
        assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==4,stats
