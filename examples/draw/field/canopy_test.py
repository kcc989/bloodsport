"""SwiftShader render, transfer function and batch-equivalence checks."""
from PIL import Image


def dark(rgb):
    def channel(byte,amount):
        x=byte/255
        linear=(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4)*amount
        return round(255*(12.92*linear if linear<=.0031308 else 1.055*linear**(1/2.4)-.055))
    return tuple(channel(x,y) for x,y in zip(rgb,(.07,.105,.21)))


def verify(page,out,url):
    page.add_init_script("""{
      window.casters=[];
      const draw=GPURenderPassEncoder.prototype.drawIndexed;
      GPURenderPassEncoder.prototype.drawIndexed=function(n,count,...rest){
        casters.push([n,count]);
        return draw.call(this,n,count,...rest);
      };
      window.shadowMaps=[];
      const begin=GPUCommandEncoder.prototype.beginRenderPass;
      GPUCommandEncoder.prototype.beginRenderPass=function(d){
        if(!d.colorAttachments.length) shadowMaps.push(d.depthStencilAttachment.depthStoreOp);
        return begin.call(this,d);
      };
    }""")
    for depth in range(3):
        page.goto(url+"canopy.html?depth="+str(depth))
        for i,name in enumerate(["hard","linear","wide","shifted","split"]):
            if i==1 or i==2:
                page.locator("#mode").click()
            if i==3:
                slider=page.locator("#sun")
                slider.focus()
                for _ in range(12):
                    slider.press("ArrowRight")
            if i==4:
                page.locator("#batch").click()
            title=["Hard","Linear","Wide","Wide","Wide"][i]
            title+=" · "+("15 draws" if i==4 else "1 draw")+" · "+("28" if i>=3 else "16")
            page.get_by_text(title,exact=True).wait_for(timeout=12000)
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
            path=out/f"canopy-{name}.png"
            page.locator("canvas").screenshot(path=path)
            image=Image.open(path).convert("RGBA")
            native=out/("canopy-"+("shifted" if i==4 else name)+".rgba")
            with page.expect_download() as event:
                page.locator("#save").click()
            assert image.tobytes()==native.read_bytes()==event.value.path().read_bytes(),(depth,name)
            count=len(image.getcolors(999999))
            if i==0:
                assert count==9
                for x,base in enumerate([(255,217,156),(235,144,114),(72,190,166)]):
                    assert image.getpixel((30+x*96,30))==(*base,255)
                    actual=image.getpixel((64+x*96,68))
                    assert max(abs(a-b) for a,b in zip(actual,dark(base)))<=1
            elif i==1:
                assert 9<count<300
            else:
                assert count>300
        assert page.evaluate("casters")==[[48,15]]+[[48,1]]*15
        assert page.evaluate("shadowMaps")==["store"]*2
        stats=page.evaluate("""()=>{
            dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
            return window.stats;
        }""")
        assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==9,stats
        assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==3,stats
        print("canopy",depth,"matched")
