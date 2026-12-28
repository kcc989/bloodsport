"""Per-pixel oracle for the two color attachments, storage texture and output."""
from PIL import Image


def reference(load,swap):
    base=Image.new("RGBA",(256,160))
    accent=base.copy()
    woven=base.copy()
    for y in range(160):
        for x in range(256):
            a=16<=x<144 and 16<=y<128
            b=112<=x<240 and 32<=y<144
            near,far=(b,a) if swap else (a,b)
            rgb=None
            if near:
                rgb=(241,123,88)
            elif far:
                rgb=(34,187,164)
            elif 8<=x<248 and 8<=y<152:
                rgb=(40,69,105)
            if 80<=x<176 and 48<=y<112 and not (load and near):
                rgb=(255,217,130)
            c=(*rgb,255) if rgb else (12,23,42,255)
            d=(rgb[1],rgb[2],rgb[0],255) if rgb else (24,35,64,255)
            base.putpixel((x,y),c)
            accent.putpixel((x,y),d)
            woven.putpixel((x,y),d if (x+y)//3%5==0 else c)
    return {"base":base,"accent":accent,"woven":woven}


def verify(page,out,url):
    page.add_init_script("""{
      window.counts={};
      for (const [obj,name] of [[GPUQueue,"submit"],[GPUCommandEncoder,"beginRenderPass"],
        [GPUCommandEncoder,"beginComputePass"],[GPURenderPassEncoder,"drawIndexed"],
        [GPURenderPassEncoder,"draw"],[GPURenderPassEncoder,"setViewport"],
        [GPURenderPassEncoder,"setScissorRect"]]){
        const original=obj.prototype[name];
        obj.prototype[name]=function(...args){
          counts[name]=(counts[name]||0)+1;
          return original.apply(this,args);
        };
      }
    }""")
    page.goto(url+"graph.html")
    for name,load,swap in [("loaded",True,False),("cleared",False,False),("swapped",True,True)]:
        if name!="loaded":
            page.locator("#depth").click()
        if swap:
            page.locator("#swap").click()
        status=("Depth loaded" if load else "Depth cleared")+" · "+("Mint" if swap else "Coral")+" first"
        page.get_by_text(status,exact=True).wait_for(timeout=10000)
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        page.locator("canvas").screenshot(path=out/f"{name}.png")
        images=reference(load,swap)
        expected=images["woven"].resize((512,320),Image.Resampling.NEAREST)
        assert Image.open(out/f"{name}.png").convert("RGBA").tobytes()==expected.tobytes()==(out/f"{name}.rgba").read_bytes()
        if name=="loaded":
            assert page.evaluate("counts")==dict(submit=1,beginRenderPass=3,beginComputePass=1,
                drawIndexed=2,draw=3,setViewport=3,setScissorRect=2)
            for key,image in images.items():
                with page.expect_download() as download:
                    page.get_by_role("button",name=key.title(),exact=True).click()
                assert download.value.path().read_bytes()==image.tobytes()==(out/f"{key}.rgba").read_bytes(),key
        print(name,"matched")
