"""Compare installed native and browser imports, serving only cooked resources."""
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from struct import pack
from subprocess import run
from threading import Thread
from playwright.sync_api import sync_playwright

web=Path("web")
native={}
for name in ("RiggedSimple","CesiumMan"):
    source=Path(name+".glb").read_bytes()
    end=20+int.from_bytes(source[12:16],"little")
    doc=json.loads(source[20:end])
    folder=web/name
    folder.mkdir()
    request={"node":2,"part":0,"clip":0}
    Path("source.glb").write_bytes(source)
    Path("request.json").write_text(json.dumps(request))
    output=run(["./cook"],check=True,text=True,capture_output=True)
    native[name]=[json.loads(row) for row in output.stdout.splitlines()]
    for item in ("manifest.json","material.json","mesh.bmas","clip.bmas","base.image"):
        if Path(item).exists():
            Path(item).rename(folder/item)
    info=json.loads((folder/"material.json").read_bytes())
    m=json.loads((folder/"manifest.json").read_bytes())
    assert info["schema"]==m["schema"]==1 and m["source_sha256"]==sha256(source).hexdigest()
    pbr=doc["materials"][0]["pbrMetallicRoughness"]
    assert max(abs(a-b) for a,b in zip(info["base"],pbr["baseColorFactor"],strict=True))<1e-6
    assert info["has_uv0"]==("TEXCOORD_0" in doc["meshes"][0]["primitives"][0]["attributes"])
    if info["has_uv0"]:
        image=(folder/"base.image").read_bytes()
        view=doc["bufferViews"][doc["images"][0]["bufferView"]]
        start=end+8+view.get("byteOffset",0)
        assert image==source[start:start+view["byteLength"]] and info["image_format"]=="jpeg"
    else:
        assert info["image_format"]=="none" and not (folder/"base.image").exists()
    assert len(set(row[-1] for row in native[name]))>1, native[name]
    print(name, native[name],info["image_format"],info["image_bytes"])

# Only exercise local mutations. The GLB and source JSON are never served.
for extra in [{"alphaMode":"BLEND"},{"normalTexture":{"index":0}}]:
    patched=json.loads(source[20:end])
    patched["materials"][0].update(extra)
    body=json.dumps(patched).encode()
    body+=b" "*(-len(body)%4)
    Path("source.glb").write_bytes(source[:8]+pack("<II",20+len(body)+len(source)-end,len(body))
                                   +source[16:20]+body+source[end:])
    failed=run(["./cook"],capture_output=True)
    assert failed.returncode!=0 and not Path("manifest.json").exists(),failed
    expected = b"only OPAQUE" if "alphaMode" in extra else b"only base color textures"
    assert expected in failed.stdout, failed

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as p:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=p.chromium.launch(executable_path="/usr/bin/chromium")
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    for name,rows in native.items():
        result=page.evaluate("""async name=>{
            const app=(await WebAssembly.instantiateStreaming(fetch("reader.wasm"))).instance.exports;
            app.__wasm_call_ctors?.();
            const alloc=bytes=>{
                const ptr=app.blood_alloc(bytes.length,16)>>>0;
                if (!ptr) throw Error("allocation");
                new Uint8Array(app.memory.buffer,ptr,bytes.length).set(bytes);
                return [ptr,bytes.length];
            };
            async function get(path) {
                const response=await fetch(path);
                if(!response.ok) throw Error(path);
                return new Uint8Array(await response.arrayBuffer());
            }
            const load=async path=>alloc(await get(name+"/"+path));
            const m=await load("manifest.json"), bytes=await get(name+"/material.json");
            const material=alloc(bytes), mesh=await load("mesh.bmas");
            const out=alloc(new Uint8Array(24))[0];
            const none=[0,0];
            function inspect(s=material,c=none,image=none,t=0) {
                return app.inspect_skin(...m,...s,...mesh,...c,...image,t,out,6);
            }
            if(inspect()!==1) throw Error("mesh only");
            const info=JSON.parse(new TextDecoder().decode(bytes));
            const legacy={...info};
            delete legacy.maps;
            if(inspect(alloc(new TextEncoder().encode(JSON.stringify(legacy))))!==1) throw Error("legacy schema");
            const other=name==="CesiumMan"?"RiggedSimple":"CesiumMan";
            if(inspect(alloc(await get(other+"/material.json")))!==0) throw Error("cross selection");
            for(const edit of [{schema:2},{base:[1,1,1,2]},{metallic:-1}]) {
                const altered=new TextEncoder().encode(JSON.stringify({...info,...edit}));
                if(inspect(alloc(altered))!==0) throw Error("invalid metadata accepted");
            }
            const flip=buf=>new Uint8Array(app.memory.buffer)[buf[0]+buf[1]-1]^=1;
            flip(mesh);
            if(inspect()!==0) throw Error("corrupt mesh");
            flip(mesh);
            const image=info.image_bytes ? await load("base.image") : none;
            if(image!==none) {
                flip(image);
                if(inspect(material,none,image)!==0) throw Error("corrupt image");
                flip(image);
            }
            const clip=await load("clip.bmas");
            const poses=[0,.37,.8].map(t=>{
                if(inspect(material,clip,image,t)!==2) throw Error("pose");
                return [...new Float32Array(app.memory.buffer,out,6)];
            });
            flip(clip);
            if(inspect(material,clip)!==0) throw Error("corrupt clip");
            return poses;
        }""",name)
        error=max(abs(a-b) for x,y in zip(rows,result,strict=True) for a,b in zip(x,y,strict=True))
        assert error<1e-5,error
        print(name,"native/Chromium max error",error)
    browser.close()
    server.shutdown()
