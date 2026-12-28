"""Validate the composed scene at its opaque, pre-bloom and display boundaries."""
from statistics import median
import numpy as np
from PIL import Image
from orbit_test import filter_reference


def verify(page,out,base):
    def raw(i,ext,dtype,shape):
        return np.fromfile(out/f"helios-{i}.{ext}",dtype).reshape(shape)
    def rgb(i):
        return raw(i,"rgba",np.uint8,(384,640,4))[:,:,:3].astype(int)
    def linear(i):
        return raw(i,"pairs","<f2",(384,640,2,4)).astype(np.float32)
    for i in range(10):
        assert (out/f"helios-{i}.reuse").read_bytes()==(out/f"helios-{i}.rgba").read_bytes()
    assert (out/"helios-3.grade").read_bytes()==(out/"helios-3.rgba").read_bytes()
    ids=raw(0,"ids",np.uint8,(384,640,4))
    assert np.all(ids[:,:,1:3]==0) and np.all(ids[:,:,3]==255)
    ids=ids[:,:,0]
    assert set(np.unique(ids))=={0,1,2,3}
    assert ids[245,450]==2 and ids[275,450]==0 and ids[287,450]==2
    full=linear(0)
    assert np.isfinite(full).all() and full.max()>8 and np.all(full[:,:,:,3]==1)
    assert np.array_equal(full,linear(3))  # bloom never changes the input
    assert np.array_equal(linear(7)[:,:,0],linear(7)[:,:,1])
    assert np.array_equal(linear(6),linear(9))  # expired burst
    marked=np.any(linear(6)[:,:,0]!=linear(6)[:,:,1],axis=2)
    assert marked.sum()>300 and np.all(ids[marked]==2)
    assert not marked[272,450] and not marked[280,450]  # occluding ring
    lit=np.any(full[:,:,0]!=linear(4)[:,:,0],axis=2)
    assert lit.sum()>1000 and np.all(ids[lit]!=0)
    print("helios peak, outline, point light",full.max(),marked.sum(),lit.sum())
    for i in [0,3]:
        scene=full[:,:,1,:3]
        result=scene+.65*filter_reference(scene,3) if i==0 else scene
        t=result/(1+result)
        expected=np.rint(255*np.where(t<=.0031308,12.92*t,1.055*t**(1/2.4)-.055))
        error=abs(expected-rgb(i))
        print("helios grade",i,error.max(),error.mean())
        assert error.max()<=1 and error.mean()<.01
    for i in [1,3,4,5,6,8]:
        delta=abs(rgb(0)-rgb(i))
        print("helios control",i,delta.max(),(delta.max(axis=2)>8).sum())
        assert delta.max()>10 and (delta.max(axis=2)>8).sum()>30
    counts=[]
    for i in [0,1,2,3,4,8,9]:
        args=raw(i,"args","<u4",(-1,))
        assert args[0]==6 and args[1]==args[4] and args[5]==0
        if i<5: assert np.array_equal(args,raw(0,"args","<u4",(-1,)))
        counts.append(int(args[1]))
    assert 500>counts[0]>counts[-2]>counts[-1]==0
    print("helios counts",counts)
    canvas=page.locator("canvas")
    def capture(i):
        path=out/f"helios-{i}.png"
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        canvas.screenshot(path=path)
        delta=abs(np.array(Image.open(path).convert("RGB"),dtype=int)-rgb(i))
        print("helios hosts",i,delta.max(),delta.mean())
        assert delta.max()<=1 and delta.mean()<.01
    def release(buffers):
        stats=page.evaluate("""()=>{
            dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
            return window.stats;
        }""")
        assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==9,stats
        assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==buffers,stats
    def slider(name,value):
        page.locator("#"+name).evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'));}",value)

    page.add_init_script("""{
      const request=GPUAdapter.prototype.requestDevice;
      GPUAdapter.prototype.requestDevice=async function(...args){
        const device=await request.apply(this,args);
        window.heliosDevice=device;
        return device;
      };
      window.frameCost=[0,0,0];
      for(const [proto,method,index] of [
          [GPUCommandEncoder.prototype,"beginRenderPass",0],
          [GPUCommandEncoder.prototype,"beginComputePass",1],
          [GPUQueue.prototype,"writeBuffer",2]]) {
        const fn=proto[method];
        proto[method]=function(...args){
          frameCost[index]+=index===2?args[4]:1;
          return fn.apply(this,args);
        };
      }
    }""")
    def cost():
        return page.evaluate("()=>{const old=frameCost;window.frameCost=[0,0,0];return old}")
    page.goto(base+"helios.html")
    page.get_by_text("1.000 s · 44 resources",exact=True).wait_for(timeout=10000)
    capture(0)
    for x,y,selected in [(450,275,0),(190,155,1),(390,90,3),(450,245,2)]:
        canvas.click(position={"x":x,"y":y})
        page.wait_for_function("i=>document.querySelector('#pick').value==i",arg=selected,timeout=5000)
        if selected<2: capture(selected+1)
    cost()
    slider("gain",0)
    capture(3)
    assert cost()==[1,0,16]
    slider("gain",65)
    slider("light",0)
    capture(4)
    slider("light",100)
    page.locator("#mode").select_option("1")
    capture(5)
    page.locator("#mode").select_option("0")
    capture(6)
    page.locator("#pick").select_option("0")
    slider("gain",0)
    capture(7)
    page.locator("#reset").click()
    cost()
    for _ in range(7): page.locator("#step").click()
    capture(8)
    assert cost()==[7*8,7*3,7*96]
    slider("time",24)
    capture(9)
    release(12)  # eleven permanent plus one ID read
    # Repeat with the uncached route, then destroy a real browser device.
    page.goto(base+"helios.html?full")
    page.get_by_text("1.000 s · 44 resources",exact=True).wait_for(timeout=10000)
    cost()
    page.locator("#step").click()
    assert cost()==[9,3,256]
    for _ in range(6): page.locator("#step").click()
    capture(8)
    page.evaluate("heliosDevice.destroy()")
    page.get_by_text("GPU device lost. Reload to rebuild the scene.",exact=True).wait_for(timeout=5000)
    assert page.locator("main").evaluate("e=>e.inert")
    release(11)
    # A fresh device requires a full initialization and fresh attachments.
    page.goto(base+"helios.html?measure")
    page.wait_for_function("()=>window.timings && !document.querySelector('main').inert",timeout=30000)
    samples=page.evaluate("window.timings")
    assert all(len(samples[str(i)])==12 for i in (1,4,5))
    stats=page.evaluate("window.profile")
    for key,label in [("1","full"),("4","retained"),("5","grade")]:
        v=samples[key]
        assert np.isclose(stats["wallMs"][label]["p50"],median(v))
        assert np.isclose(stats["wallMs"][label]["p95"],np.percentile(v,95))
    print("helios browser",stats)
    sample=page.evaluate("window.inspectFrame()")
    expected=raw(0,"pairs","<u2",(-1,8))[::512].flatten()
    assert np.array_equal(sample,expected)
    release(13)  # optional meter plus one staging buffer
