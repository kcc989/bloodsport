"""Verify stable culling, compositing and deterministic seeking."""
from struct import unpack_from,pack
from PIL import Image


def reference(payload):
    width,height,time,count=unpack_from("<fffI",payload)
    records=[]
    for i in range(count):
        start=16+i*64
        row=payload[start:start+64]
        x,y,_,size,vx,vy,_,_,_,_,_,alpha=unpack_from("<12f",row)
        pad=size/2+.5
        if (size>0 and alpha>0 and max(x,x-time*vx)+pad>0 and min(x,x-time*vx)-pad<width
            and max(y,y-time*vy)+pad>0 and min(y,y-time*vy)-pad<height):
            records.append(row)
    return pack("<4I",6,len(records),0,0)+b"".join(records)


def verify(page,out,url):
    page.goto(url+"silk.html")
    canvas=page.locator("canvas")
    frames=[]
    def seek(t):
        page.locator("#time").evaluate("(e,t)=>{e.value=t;e.dispatchEvent(new Event('input'));}",t)
    for i in range(8):
        if 1<=i<=5:
            page.get_by_role("button",name=["Trails","Emitter","Decal","Shadows","Reset"][i-1],exact=True).click()
        if i==6:
            canvas.click(position={"x":80,"y":220})
            seek(1720)
        if i==7: seek(0)
        text="1100 ms · 256,280" if i<6 else ("1720" if i==6 else "0")+" ms · 80,220"
        page.get_by_text(text+" · 22 resources",exact=True).wait_for(timeout=15000)
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        canvas.screenshot(path=out/f"silk-{i}.png")
        image=Image.open(out/f"silk-{i}.png").convert("RGBA").tobytes()
        assert image==(out/f"silk-{i}.rgba").read_bytes(),("pixels",i)
        frames.append(image)
        oracle=reference((out/f"silk-{i}.input").read_bytes())
        with page.expect_download() as event:
            page.locator("#save").click()
        assert oracle[16:]==(out/f"silk-{i}.records").read_bytes(),("native",i)
        assert event.value.path().read_bytes()==oracle,("web",i)
        print("silk",i,"matched",len(oracle[16:])//64)
    assert frames[0]==frames[5]
    assert all(sum(x!=y for x,y in zip(a,b))>1000 for a,b in zip(frames,frames[1:]))
    page.locator("#play").click()
    page.wait_for_function("Number(document.querySelector('#time').value)>100")
    page.locator("#play").click()
    stats=page.evaluate("""()=>{
        dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
        return window.stats;
    }""")
    assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==3,stats
    assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==20,stats
