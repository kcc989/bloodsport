"""Stable visibility, indirect counts and source-over images at two capacities."""
import base64
from PIL import Image
import numpy as np



def composite(out,records,ids):
    # Window inside the clear center of all four vanes and above the floor.
    y,x=np.mgrid[148:213:3,273:368:3]+.5
    bare=np.fromfile(out/"vesper-34.rgba",np.uint8).reshape(384,640,4)
    base=bare[y.astype(int),x.astype(int),:3]/255
    rgb=np.where(base<=.04045,base/12.92,((base+.055)/1.055)**2.4)
    for p in records[ids]:
        radius=p[3]/2
        if radius<=0: continue
        radial=np.hypot(x-p[0],y-p[1])
        if radial.min()>radius: continue
        u=np.clip((radial/radius-.07)/.93,0,1)
        a=np.clip(radius+.5-radial,0,1)*min(1,2*radius)*(1-u*u*(3-2*u))
        a*=min(1,p[14]/.2)*min(1,(p[15]-p[14])/.65)
        rgb+=(p[8:11]-p[11]*rgb)*a[:,:,None]
    srgb=np.where(rgb<=.0031308,rgb*12.92,1.055*rgb**(1/2.4)-.055)
    return np.rint(np.clip(srgb,0,1)*255)


def verify(page,out,base):
    for size,offset,first in [(500,100,10),(5000,200,14)]:
        def read(i):
            return (out/f"vesper-{offset+i}.bin").read_bytes()
        def rgb(i):
            return np.fromfile(out/f"vesper-{offset+i}.rgba",np.uint8).reshape(384,640,4)[:,:,:3].astype(int)
        assert np.array_equal(rgb(0),rgb(1))
        assert np.array_equal(rgb(2),rgb(6))
        for i,j in [(0,2),(4,5),(2,3)]:
            delta=abs(rgb(i)-rgb(j))
            print("order image",size,i,j,delta.max(),delta.mean(),(delta.max(axis=2)>8).sum())
            assert delta.max()>20 and (delta.max(axis=2)>8).sum()>500
        orders={}
        for i in (1,2,3,5,6,7):
            source=np.frombuffer(read(i),"<f4").reshape(size,16)
            x,y,z,d=source[:,:4].T
            r=d*.5+.5
            keep=(source[:,14]<source[:,15])&(source[:,11]>0)&(z>0)&(d>0)
            keep&=(x+r>0)&(x-r<640)&(y+r>0)&(y-r<384)
            ids=np.flatnonzero(keep)
            total=len(ids)
            if i==3: ids=ids[:size//4]
            if i!=1: ids=ids[np.argsort(-z[ids],kind="stable")]
            args=np.frombuffer(read(10+i),"<u4")
            assert np.array_equal(args[:8],[6,len(ids),0,0,total,0,0,0])
            assert np.array_equal(args[8:8+len(ids)],ids)
            assert read(20+i)[:len(ids)*64]==source[ids].tobytes()
            orders[i]=ids
            if i==2 and size==5000: assert (np.diff(z[ids])==0).sum()>=2000
        assert np.array_equal(orders[2],orders[6])
        assert not np.array_equal(orders[2],orders[5])
        assert len(orders[7])==0
        records=np.frombuffer(read(2),"<f4").reshape(size,16).astype(float)
        reference=composite(out,records,orders[2])
        for i in (0,2):
            error=abs(reference-rgb(i)[148:213:3,273:368:3])
            print("order reference",size,i,error.max(),error.mean())
            if i==2: assert error.max()<=6 and error.mean()<.25
            else: assert error.mean()>2
        page.goto(base+f"vesper.html?order={size}&measure")
        page.wait_for_function("()=>window.timings && !document.querySelector('main').inert",timeout=30000)
        print("order browser median us",size,np.median(page.evaluate("window.timings"),axis=1))
        canvas,mode=page.locator("canvas"),page.locator("#mode")
        def capture(i):
            file=out/f"order-{size}-{i}.png"
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
            canvas.screenshot(path=file)
            delta=abs(np.array(Image.open(file).convert("RGB"),dtype=int)-rgb(i))
            print("order hosts",size,i,delta.max(),delta.mean())
            assert delta.max()<=1 and delta.mean()<.01
            if i in orders:
                length=32+4*len(orders[i])
                args=base64.b64decode(page.evaluate(f"window.snapshot(20,{length})"))
                assert args==read(10+i)[:length]
        capture(0)
        for i in range(1,4):
            mode.select_option(str(first+i))
            capture(i)
        mode.select_option(str(first))
        canvas.click(position={"x":512,"y":200})
        capture(4)
        mode.select_option(str(first+2))
        capture(5)
        canvas.click(position={"x":320,"y":200})
        capture(6)
        page.locator("#time").press("End")
        capture(7)
        stats=page.evaluate("""()=>{
            dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
            return window.stats;
        }""")
        assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==2,stats
        assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==14,stats
