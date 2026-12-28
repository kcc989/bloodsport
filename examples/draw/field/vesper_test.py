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


def verify(page,out,base):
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
