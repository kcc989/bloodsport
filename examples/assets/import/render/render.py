"""Offline cook and native + Chromium draw proof for the installed source kit."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import os
from shutil import copyfile
from subprocess import run
from threading import Thread

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
from cook_texture import cook
import asset_gpu
from maps import fixture,deliver
from export import export,originals,invoke

lit=os.environ.get("LIT_BASE_LEVEL")=="1"
full=os.environ.get("FULL_RIG")=="1"
web=Path("web")
lib=c.CDLL("./reader.so")
span=[c.c_void_p,c.c_size_t]
lib.draw_skin.argtypes=span*5+[c.c_float]*2+span*2
lib.publish_base.argtypes=span*5
lib.publish_map.argtypes=[c.c_uint]+span*5


def inputs(*arrays):
    return [field for data in arrays for field in (data,len(data))]


def scene(name,nodes,clip,times,order=None):
    source=Path(name+".glb").read_bytes()
    doc=json.loads(source[20:20+int.from_bytes(source[12:16],"little")])
    if lit:
        from lighting import validate_fixture,capture_lit
        validate_fixture(doc,nodes)
    if name=="alien":
        from authored import check_rejections,verify_images,verify_pose
        check_rejections(source,doc)
    Path("source.glb").write_bytes(source)
    scene_dir=web/name
    exported=bool(order) or full or name=="RiggedSimple"
    if exported:
        if order:
            args=["--clip",str(clip),"--export",scene_dir]
            refused=invoke(name+".glb",*args,"--white-limit",".008",code=1)
            assert not scene_dir.exists() and refused["parts"][2]["status"]=="unsupported"
            report=invoke(name+".glb",*args,"--white-limit",".009")
            assert [p["part"] for p in report["parts"]]==sorted(order)
            assert all(p["node"]==nodes[0] and not p["textures"] for p in report["parts"])
            catalog=report["parts"]
        else:
            catalog=export(name,doc,source,scene_dir,nodes)
        images=originals(doc,source)
    else:
        scene_dir.mkdir()
    textures={}
    parts=[]
    frames=[[] for _ in times]
    topology=[]
    controls=[]
    start=0
    groups=[]
    selections=[(nodes[0],i) for i in order] if order else [(node,0) for node in nodes]
    for node,primitive in selections:
        if exported:
            row=catalog[primitive if order else node]
            folder=row["folder"]
            textures=row["textures"]
        else:
            folder=str(node)
            request=dict(node=node,part=0,clip=clip,channels=name in ("MappedKnight","alien"),
                         budget=16777216 if name=="alien" else 8388608)
            Path("request.json").write_text(json.dumps(request))
            run(["./cook"],check=True,stdout=-1)
        prim=doc["meshes"][doc["nodes"][node]["mesh"]]["primitives"][primitive]
        n=doc["accessors"][prim["attributes"]["POSITION"]]["count"]
        count=doc["accessors"][prim["indices"]]["count"]
        part=scene_dir/folder
        files=["manifest.json","material.json","mesh.bmas","clip.bmas"]
        if exported and row["morph_bytes"]:
            files.append("morph.bmas")
        if not exported:
            part.mkdir()
            for path in files:
                Path(path).rename(part/path)
        blobs=[(part/f).read_bytes() for f in files]
        if len(blobs)==4:
            blobs.append(b"")
        material=json.loads(blobs[1])
        assert material["morph_bytes"]==len(blobs[4])
        if full:
            assert material["schema"]==3
            print("bundle",node,material["morph_bytes"],material["white_error"])
        assert material["has_uv0"]==("TEXCOORD_0" in prim["attributes"])
        # A shared textured draw requires identical bindings.
        identity=[material[k] for k in ("base","image_sha256","has_uv0","material","metallic","roughness","emissive","double_sided","maps")]
        if name=="alien":
            verify_images(source,doc,material)
        if order:
            assert not material["image_bytes"] and not material["maps"]
            original=doc["materials"][prim["material"]]
            pbr=original["pbrMetallicRoughness"]
            assert material["material"]==prim["material"] and material["double_sided"]==original["doubleSided"]
            assert np.allclose([material["metallic"],material["roughness"]],
                               [pbr["metallicFactor"],pbr["roughnessFactor"]])
            groups.append((blobs[0],blobs[1],count))
        if parts:
            assert order or identity==shared
        else:
            shared=identity
            first=blobs[:2]
        parts.append(dict(node=node,n=n,count=count,folder=folder))
        if material["image_bytes"]:
            if not exported:
                image=Path("base.image").read_bytes()
                Path("base.image").unlink()
            if len(parts)==1:
                if exported:
                    image=images[material["image_sha256"]]
                    stem=scene_dir/textures["base"]
                    artifact,meta=stem.with_suffix(".bmas").read_bytes(),stem.with_suffix(".json").read_bytes()
                else:
                    artifact,meta=cook(image)
                    (scene_dir/"texture.bmas").write_bytes(artifact)
                    (scene_dir/"texture.json").write_bytes(meta)
                original=Image.open(BytesIO(image)).convert("RGBA")
                width,height=original.size
        else:
            assert not Path("base.image").exists()
            artifact=meta=b""
            width=height=1
            original=Image.new("RGBA",(1,1),"white")
        ids=np.empty(count,np.uint32)
        for row,t in enumerate(times):
            v=np.empty((n,8),np.float32)
            assert lib.draw_skin(*inputs(*blobs),t,1,v.ctypes.data,v.size,ids.ctypes.data,count)==1
            assert np.isfinite(v).all() and ids.max()<n
            if not material["has_uv0"]:
                assert not v[:,6:].any()
            if name=="alien":
                verify_pose(source,doc,node,prim,t,v,material)
            if full and row==0:
                # Other nodes share the same image descriptors. Their material
                # records must nevertheless remain bound to their own meshes.
                previous=v.copy()
                if node!=0:
                    assert lib.draw_skin(*inputs(blobs[0],first[1],*blobs[2:]),t,1,
                                         v.ctypes.data,v.size,ids.ctypes.data,count)==0
                for edit in [{"white_error":.01},{"morph_sha256":"0"*64},{"schema":2,"white_error":.001}]:
                    altered=json.dumps(material|edit).encode()
                    assert lib.draw_skin(*inputs(blobs[0],altered,*blobs[2:]),t,1,
                                         v.ctypes.data,v.size,ids.ctypes.data,count)==0
                assert np.array_equal(v,previous)
            if blobs[4] and row==0:
                previous=v.copy()
                for wrong in [b"",blobs[4][:-1],blobs[4][:-1]+bytes([blobs[4][-1]^1])]:
                    assert lib.draw_skin(*inputs(*blobs[:4],wrong),t,1,v.ctypes.data,v.size,ids.ctypes.data,count)==0
                    assert np.array_equal(v,previous)
            if full and row==1:
                neutral=np.empty_like(v)
                assert lib.draw_skin(*inputs(*blobs),t,0,neutral.ctypes.data,neutral.size,ids.ctypes.data,count)==1
                controls.append(neutral)
            frames[row].append(v)
        topology.append(ids+start)
        start+=n
    rgba=np.zeros((height,width,4),np.uint8)
    def publish(payload):
        return lib.publish_base(*inputs(*first,meta,payload),rgba.ctypes.data,rgba.size)
    assert publish(artifact)==1 and rgba.tobytes()==original.tobytes()
    if artifact:
        stale=json.loads(meta)
        stale["source_sha256"]="0"*64
        assert lib.publish_base(*inputs(*first,json.dumps(stale).encode(),artifact),rgba.ctypes.data,rgba.size)==0
        no_uv=json.loads(first[1])
        no_uv["has_uv0"]=False
        assert lib.publish_base(*inputs(first[0],json.dumps(no_uv).encode(),meta,artifact),rgba.ctypes.data,rgba.size)==0
        assert rgba.tobytes()==original.tobytes()
        corrupt=artifact[:-1]+bytes([artifact[-1]^1])
        for bad in (b"",artifact[:-1],corrupt):
            assert publish(bad)==0 and rgba.tobytes()==original.tobytes()
    frames=[np.concatenate(v) for v in frames]
    xyz=np.concatenate(frames)[:,:3]
    low,high=xyz.min(axis=0),xyz.max(axis=0)
    center=(low+high)/2
    scale=float(2/(high-low).max())
    for vertices in frames:
        vertices[:,:3]=(vertices[:,:3]-center)*scale
    probes=[len(v)//3 for v in frames]
    samples=[v[i].tolist() for v,i in zip(frames,probes)]
    # Shared camera and neutral clear from the SDK indexed mesh example.
    x,z=(1.,0.) if full else (.87,-.49305)
    camera=[x,0,z,3.7,z*.2,.9798,-x*.2,3.7,z*.9798,-.2,-x*.9798,.1,-z*4.899,1,x*4.899,20]
    job=dict(name=name,grouped=bool(order),textures=textures,parts=parts,times=times,width=width,height=height,
             center=center.tolist(),scale=scale,camera=camera,tint=shared[0],samples=samples)
    print(name, "vertices",start,"image",width,height,"bounds",low,high,flush=True)
    ids=np.concatenate(topology)
    if name=="alien":
        job["reference"]=[v.ravel().tolist() for v in frames]
    if not material["maps"] and not order:
        diffuse=[Image.fromarray(i).convert("RGB") for i in asset_gpu.draw_mesh(frames,ids,job["camera"],job["tint"],rgba)]
    if lit:
        maps=deliver(lib,material,first,scene_dir,cook,inputs,textures,images if exported else {})
        captures=frames.copy()
        if full:
            neutral=np.concatenate(controls)
            neutral[:,:3]=(neutral[:,:3]-center)*scale
            captures.append(neutral)
        shaded=capture_lit(lib,job,captures,ids,rgba,first,material,maps,groups)
        if maps or order:
            return [(dict(job,lit=True),shaded)]
        for a,b in zip(diffuse,shaded,strict=True):
            delta=np.max(abs(np.asarray(a,int)-np.asarray(b,int)),axis=2)
            changed=np.count_nonzero(delta>20)
            print("lit vs diffuse",name,changed)
            assert changed>500
        return [(job,diffuse),(dict(job,lit=True),shaded)]
    return [(job,diffuse)]


if os.environ.get("GROUPS_VIEW")=="1":
    order=[int(part) for part in os.environ["GROUP_ORDER"].split(",")]
    print("Caller order",order)
    jobs=scene("mannequiny",[45],5,[.07,.33],order=order)
elif os.environ.get("AUTHORED")=="1":
    jobs=scene("alien",range(8) if full else [1,2,5],0,[3.94,5.13])
else:
    jobs=scene("RiggedSimple",[2],0,[.1,1.05])+scene("Knight",range(50,56),48,[.05,.31])
    if lit:
        fixture()
        mapped=scene("MappedKnight",range(50,56),48,[.05,.31])
        for a,b in zip(jobs[-1][1],mapped[0][1],strict=True):
            changed=(np.max(abs(np.asarray(a,int)-np.asarray(b,int)),axis=2)>12).sum()
            print("mapped vs original",changed)
            assert changed>500
        jobs.extend(mapped)
copyfile(Path(__file__).with_name("view.js"),web/"view.js")
(web/"index.html").write_text('<link rel="icon" href="data:,"><canvas width="384" height="384"></canvas>')
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=p.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    for job,frames in jobs:
        label=("full-" if full else "")+("lit-" if job.get("lit") else "")+job["name"]
        page.evaluate("async job=>(await import('./view.js')).show(job)",job)
        def capture_canvas():
            return Image.open(BytesIO(page.locator("canvas").screenshot())).convert("RGB")
        first=capture_canvas()
        page.evaluate("async()=>{reject();await draw(0)}")
        assert np.array_equal(first,capture_canvas())
        page.evaluate("()=>draw(1)")
        second=capture_canvas()
        if full:
            # Keep time and lighting constant and zero the instance's
            # facial weights. Re-enable them and check deterministic replay.
            page.evaluate("()=>draw(1,0)")
            neutral=capture_canvas()
            effect=np.max(abs(np.asarray(neutral,int)-np.asarray(second,int)),axis=2)
            print("same-pose facial pixels",np.count_nonzero(effect>12))
            assert np.count_nonzero(effect>12)>100
            neutral.save(f"import-{label}-neutral.png")
            baseline=frames.pop()
            difference=abs(np.asarray(neutral,int)-np.asarray(baseline,int))
            print("neutral native/browser mean and max",difference.mean(),difference.max())
            assert difference.mean()<.02 and (difference.max(axis=2)>3).sum()<25
            page.evaluate("()=>draw(1)")
            assert np.array_equal(second,capture_canvas())
        page.evaluate("()=>closeScene()")
        changed=np.count_nonzero(np.max(abs(np.asarray(first,int)-np.asarray(second,int)),axis=2)>12)
        print(label,"changed pixels",changed)
        assert changed>100
        for row,(ref,shown) in enumerate(zip(frames,[first,second],strict=True)):
            diff=abs(np.asarray(ref,int)-np.asarray(shown,int))
            print(label,row,"native/browser mean and max",diff.mean(),diff.max())
            shown.save(f'import-{label}-{row}.png')
            assert diff.mean()<.02 and (diff.max(axis=2)>3).sum()<25
    browser.close()
    server.shutdown()
