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
from gpu import capture
from maps import fixture,deliver

lit=os.environ.get("LIT_BASE_LEVEL")=="1"
web=Path("web")
lib=c.CDLL("./reader.so")
span=[c.c_void_p,c.c_size_t]
lib.draw_skin.argtypes=span*4+[c.c_float]+span*2
lib.publish_base.argtypes=span*5
lib.publish_map.argtypes=[c.c_uint]+span*5


def inputs(*arrays):
    return [field for data in arrays for field in (data,len(data))]


def scene(name,nodes,clip,times):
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
    scene_dir.mkdir()
    parts=[]
    frames=[[] for _ in times]
    topology=[]
    start=0
    for node in nodes:
        Path("request.json").write_text(json.dumps(dict(node=node,part=0,clip=clip,channels=name in ("MappedKnight","alien"),
                                                    budget=16777216 if name=="alien" else 8388608)))
        run(["./cook"],check=True,stdout=-1)
        prim=doc["meshes"][doc["nodes"][node]["mesh"]]["primitives"][0]
        n=doc["accessors"][prim["attributes"]["POSITION"]]["count"]
        count=doc["accessors"][prim["indices"]]["count"]
        part=scene_dir/str(node)
        part.mkdir()
        files=["manifest.json","material.json","mesh.bmas","clip.bmas"]
        for path in files:
            Path(path).rename(part/path)
        blobs=[(part/f).read_bytes() for f in files]
        material=json.loads(blobs[1])
        assert material["has_uv0"]==("TEXCOORD_0" in prim["attributes"])
        # This fixture batches only identical material bindings.
        identity=[material[k] for k in ("base","image_sha256","has_uv0","material","metallic","roughness","emissive","double_sided","maps")]
        if name=="alien":
            verify_images(source,doc,material)
        if parts:
            assert identity==shared
        else:
            shared=identity
            first=blobs[:2]
        parts.append(dict(node=node,n=n,count=count))
        if material["image_bytes"]:
            image=Path("base.image").read_bytes()
            Path("base.image").unlink()
            if len(parts)==1:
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
            assert lib.draw_skin(*inputs(*blobs),t,v.ctypes.data,v.size,ids.ctypes.data,count)==1
            assert np.isfinite(v).all() and ids.max()<n
            if not material["has_uv0"]:
                assert not v[:,6:].any()
            if name=="alien":
                verify_pose(source,doc,prim,t,v)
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
    x,z=(.87,-.49305)
    camera=[x,0,z,3.7,z*.2,.9798,-x*.2,3.7,z*.9798,-.2,-x*.9798,.1,-z*4.899,1,x*4.899,20]
    job=dict(name=name,parts=parts,times=times,width=width,height=height,
             center=center.tolist(),scale=scale,camera=camera,tint=shared[0],samples=samples)
    print(name, "vertices",start,"image",width,height,"bounds",low,high,flush=True)
    ids=np.concatenate(topology)
    if name=="alien":
        job["reference"]=[v.ravel().tolist() for v in frames]
    if not material["maps"]:
        diffuse=capture(job,frames,ids,rgba)
    if lit:
        maps=deliver(lib,material,first,scene_dir,cook,inputs)
        shaded=capture_lit(lib,job,frames,ids,rgba,first,material,maps)
        if maps:
            return [(dict(job,lit=True),shaded)]
        for a,b in zip(diffuse,shaded,strict=True):
            delta=np.max(abs(np.asarray(a,int)-np.asarray(b,int)),axis=2)
            changed=np.count_nonzero(delta>20)
            print("lit vs diffuse",name,changed)
            assert changed>500
        return [(job,diffuse),(dict(job,lit=True),shaded)]
    return [(job,diffuse)]


if os.environ.get("AUTHORED")=="1":
    jobs=scene("alien",[1,2,5],0,[3.94,5.13])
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
        label=("lit-" if job.get("lit") else "")+job["name"]
        page.evaluate("async job=>(await import('./view.js')).show(job)",job)
        def capture_canvas():
            return Image.open(BytesIO(page.locator("canvas").screenshot())).convert("RGB")
        first=capture_canvas()
        page.evaluate("async()=>{reject();await draw(0)}")
        assert np.array_equal(first,capture_canvas())
        page.evaluate("()=>draw(1)")
        second=capture_canvas()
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
