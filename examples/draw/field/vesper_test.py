"""Vesper particle state, linear depth and presentation conformance."""
import base64
from PIL import Image
import numpy as np


def state(out,k):
    return (out/f"vesper-{k}.bin").read_bytes()


def verify_native(out):
    def records(k):
        return np.frombuffer(state(out,k),"<f4").reshape(512,16)
    seed=records(0)
    p=seed[:509].astype(float)
    assert np.all(p[:,14]==0) and np.all((p[:,15]>1)&(p[:,15]<=2.6))
    force=np.array([23,85,.11])
    worst=np.zeros(2)
    for k in range(25):
        got=records(k)
        assert got[509:].tobytes()==seed[509:].tobytes()
        assert got[:,[3,*range(7,14),15]].tobytes()==seed[:,[3,*range(7,14),15]].tobytes()
        live=got[:509]
        life=p[:,15:16]
        assert np.array_equal(live[:,14:15],np.minimum(life,k/8))
        # Retired records keep their final live sample, even after further dispatches.
        t=np.minimum(k,np.ceil(life*8)-1)/8
        decay=np.exp(-.62*t)
        a=(1-decay)/.62
        b=(t-a)/.62
        pos=p[:,:3]+a*p[:,4:7]+b*force
        vel=decay*p[:,4:7]+a*force
        worst=np.maximum(worst,[abs(pos-live[:,:3]).max(),abs(vel-live[:,4:7]).max()])
    print("vesper state worst",worst)
    assert np.all(worst<.0005)
    assert state(out,25)==state(out,8)

    def rgb(i):
        return np.fromfile(out/f"vesper-{i}.rgba",np.uint8).reshape(384,640,4)[:,:,:3].astype(int)
    assert np.array_equal(rgb(9),rgb(2))
    diff=abs(rgb(0)-rgb(1))
    changed=diff.max(axis=2)>0
    print("vesper intersection",changed.sum(),diff.max(),diff[changed].mean())
    assert changed.sum()>1000 and diff.max()>20 and np.array_equal(rgb(0)[:60],rgb(1)[:60])
    assert np.count_nonzero(rgb(0)!=rgb(4))>10000
    ramp=np.clip((np.arange(640)+.5)/320-.5,0,1)
    expected=np.rint(255*np.where(ramp<=.0031308,ramp*12.92,1.055*ramp**(1/2.4)-.055))
    for i in range(5,9):
        error=abs(rgb(i)-expected[:,None])
        print("vesper chart",i,error.max(),error.mean())
        assert error.max()<=1


def verify_screen(page,out,base):
    verify_native(out)
    page.goto(base+"vesper.html?measure")
    page.wait_for_function("()=>window.timings && !document.querySelector('main').inert",timeout=15000)
    times=page.evaluate("window.timings")
    print("vesper browser step us",np.median(times),max(times))
    def capture(i):
        file=out/f"vesper-{i}.png"
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        page.locator("canvas").screenshot(path=file)
        web=np.array(Image.open(file).convert("RGB"),dtype=int)
        native=np.fromfile(out/f"vesper-{i}.rgba",np.uint8).reshape(384,640,4)
        delta=abs(web-native[:,:,:3])
        print("vesper hosts",i,delta.max(),delta.mean())
        assert delta.max()<=1 and delta.mean()<.01
    def snapshot(k):
        assert base64.b64decode(page.evaluate("window.snapshot()"))==state(out,k)
    mode=page.locator("#mode")
    capture(0)
    snapshot(8)
    for _ in range(7): page.locator("#step").click()
    capture(3)
    snapshot(15)
    page.locator("#reset").click()
    mode.select_option("1")
    capture(1)
    mode.select_option("6")
    capture(2)
    mode.select_option("0")
    page.locator("canvas").click(position={"x":216,"y":334})
    capture(4)
    for i in range(2,6):
        mode.select_option(str(i))
        capture(i+3)
    page.locator("#reset").click()
    page.locator("#time").press("End")
    capture(9)
    snapshot(24)
    page.locator("#step").click()
    snapshot(0)
    stats=page.evaluate("""()=>{
        dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
        return window.stats;
    }""")
    assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==2,stats
    assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==8,stats


def world_reference(out):
    def rows(i):
        return np.frombuffer(state(out,i),"<f4").reshape(512,16)[:509].astype(float)
    seed=rows(35)
    errors=np.zeros(4)
    for i,(x,tick) in enumerate([(320,8),(128,8),(512,8),(320,8),(320,8),(320,0),(320,15),(320,24)]):
        world,projected=rows(30+i),rows(40+i)
        if i<5: assert state(out,30+i)==state(out,30)
        # Closed-form world trajectory, then perspective through an independent
        # camera model. Compare projection separately to isolate round-off.
        t=np.minimum(tick,np.ceil(seed[:,15:16]*8)-1)/8
        a=-np.expm1(-.62*t)/.62
        pos=seed[:,:3]+seed[:,4:7]*a+np.array([.23,-.85,.11])*(t-a)/.62
        yaw=(x-320)/480
        dolly=(x-320)*.004
        rel=world[:,:3]-[yaw*(4-dolly),0,dolly]
        basis=np.hypot(yaw,1)
        z=(rel[:,2]-rel[:,0]*yaw)/basis
        keep=(z>=1)&(z<=9)&(world[:,14]<world[:,15])
        assert np.all(projected[~keep]==0)
        got=projected[keep]
        depth=z[keep]
        if not len(depth): continue
        screen=rel[keep]@np.array([[1/basis,0],[0,-1],[yaw/basis,0]])
        center=screen*(384/depth[:,None])+[320,192]
        diameter=world[keep,3]*384/depth
        rgba=world[keep,8:12]*np.clip((depth[:,None]-1)*4,0,1)
        assert abs(got[:,8:12]-rgba).max()<1e-6
        errors=np.maximum(errors,[abs(world[:,:3]-pos).max(),abs(got[:,2]-depth).max(),
                                  abs(got[:,:2]-center).max(),abs(got[:,3]-diameter).max()])
    print("orrery max motion,depth,px,size",errors)
    assert np.all(errors<[.00002,.00001,.002,.0002])
    assert np.array_equal(rows(45)[:8,2],[0,0,0,1,1.125,1.25,9,0])
    assert state(out,47)==bytes(32768)

    # At the center camera, independently intersect floor rays and exclude
    # samples near any brass vane. Composite over the captured empty floor.
    y,x=np.mgrid[243:293:2,224:416:2]+.5
    depth=.70*384/(y-192)
    mask=np.ones(x.shape,bool)
    for k in range(4):
        layer=6.25-.91*k
        radius=np.hypot(x-320,y-192)*layer/384
        mask&=(depth<layer)|(abs(radius-(2.78-.65*k))>.11)
    x,y,depth=x[mask],y[mask],depth[mask]
    def pixels(i):
        image=np.fromfile(out/f"vesper-{i}.rgba",np.uint8).reshape(384,640,4)
        return image[y.astype(int),x.astype(int),:3].astype(float)
    base=pixels(34)/255
    changed=abs(pixels(30)-pixels(33)).max(axis=1)
    print("orrery floor samples, changed, peak",len(x),(changed>1).sum(),changed.max())
    assert (changed>1).sum()>30 and changed.max()>10
    for i in (30,33):
        color=np.where(base<=.04045,base/12.92,((base+.055)/1.055)**2.4)
        for p in rows(40):
            r=p[3]/2
            if not r: continue
            radial=np.hypot(x-p[0],y-p[1])
            u=np.clip((radial/r-.07)/.93,0,1)
            alpha=np.clip(r+.5-radial,0,1)*min(1,2*r)*(1-u*u*(3-2*u))
            alpha*=min(1,p[14]/.2)*min(1,(p[15]-p[14])/.65)
            alpha*=np.clip((depth-p[2])/.64,0,1) if i==30 else depth>p[2]
            color+=(p[8:11]-color*p[11])*alpha[:,None]
        expected=np.where(color<=.0031308,color*12.92,1.055*color**(1/2.4)-.055)
        error=abs(pixels(i)-np.rint(np.clip(expected,0,1)*255))
        print("orrery floor disagreement",i,error.max(),error.mean())
        assert error.max()<=3 and error.mean()<.3


def verify(page,out,base):
    verify_screen(page,out,base)
    world_reference(out)
    page.goto(base+"vesper.html?world&measure")
    page.wait_for_function("()=>window.timings && !document.querySelector('main').inert",timeout=15000)
    times=page.evaluate("window.timings")
    print("orrery projection us",np.median(times),max(times))
    canvas=page.locator("canvas")
    def capture(i):
        file=out/f"orrery-{i}.png"
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        canvas.screenshot(path=file)
        web=np.array(Image.open(file).convert("RGB"),dtype=int)
        native=np.fromfile(out/f"vesper-{30+i}.rgba",np.uint8).reshape(384,640,4)
        delta=abs(web-native[:,:,:3])
        print("orrery hosts",i,delta.max(),delta.mean())
        assert delta.max()<=1 and delta.mean()<.01
        for handle,offset in [(1,30),(12,40)]:
            assert base64.b64decode(page.evaluate(f"window.snapshot({handle})"))==state(out,offset+i)
    capture(0)
    for i,x in enumerate([128,512,320]):
        canvas.click(position={"x":x,"y":208})
        if i<2: capture(i+1)
    for i in (8,9):
        page.locator("#mode").select_option(str(i))
        capture(i-5)
    page.locator("#mode").select_option("7")
    page.locator("#time").press("Home")
    capture(5)
    page.locator("#reset").click()
    for _ in range(7): page.locator("#step").click()
    capture(6)
    page.locator("#time").press("End")
    capture(7)
    stats=page.evaluate("""()=>{
        dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
        return window.stats;
    }""")
    assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==2,stats
    assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==21,stats
