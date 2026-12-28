import {litTarget, litCache, litShader} from "./lit.js";

const canvas = document.querySelector("canvas"), label = document.querySelector("footer");
function session() {
  const events = new AbortController(), options = {signal: events.signal};
  let device, app, target, request, cache;
  const blocks = [];
  function alloc(n) {
    const p = app.blood_alloc(n, 16) >>> 0;
    if (!p) throw Error("WASM allocation failed");
    blocks.push([p, n]);
    return p;
  }
  function close(error) {
    if (events.signal.aborted) return;
    events.abort();
    cancelAnimationFrame(request);
    target?.close();
    cache?.evict("scene");
    for (const [p, n] of blocks) app.blood_free(p, n);
    device?.destroy();
    if (error) label.textContent = error.message;
  }
  async function start() {
    const adapter = await navigator.gpu?.requestAdapter();
    if (!adapter) throw Error("WebGPU adapter unavailable");
    device = await adapter.requestDevice();
    const {instance} = await WebAssembly.instantiateStreaming(fetch("./rig.wasm"));
    app = instance.exports;
    app.__wasm_call_ctors?.();
    const params = new URLSearchParams(location.search);
    const shell = params.get("mesh") === "shell", gpu = params.get("skin") !== "cpu";
    const paint=params.get("mesh")==="paint";
    const directions = paint || params.get("mesh") === "frames";
    const morph = directions || params.get("mesh") === "morph";
    if (morph && !gpu) throw Error("Morph needs compute skinning");
    const cooked = params.get("mesh") === "cooked";
    const studio = cooked || params.get("mesh") === "studio";
    if (studio && !gpu) throw Error("Studio needs compute skinning");
    const knight = morph || studio || ["knight","knight-low"].includes(params.get("mesh"));
    const shadowSize = Number(params.get("shadow") ?? 1024);
    const frames = shell ? 240 : 120, limit = shell || knight ? 10280 : 2048;
    if (shell) document.querySelector("header").lastChild.textContent = "Flex study";
    if (knight) document.querySelector("header").lastChild.textContent = paint ? "KayKit / Materials" : directions ? "KayKit / Surface frames" : morph ? "KayKit / Shape" : "KayKit / Run";
    const name = studio ? "knight" : knight ? params.get("mesh") : shell ? "shell" : "robot";
    const bind = alloc(limit*48), poses = alloc(frames*64*48);
    const indices = alloc(65536*4), counts = alloc(16), view = alloc(112);
    const lanes = directions ? 25 : 6;
    const offsets = morph ? alloc(limit*lanes*4) : 0, curves = morph ? alloc(960) : 0, weights = morph ? alloc(400) : 0;
    const destination = [bind, limit, poses, frames*64, indices, 65536, counts, 4];
    async function bytes(path, limit) {
      const response = await fetch(path);
      if (!response.ok) throw Error("Missing "+path);
      const data = new Uint8Array(await response.arrayBuffer());
      if (!data.length || data.length>limit) throw Error("Invalid length "+path);
      return data;
    }
    function stage(data) {
      const ptr = alloc(data.length);
      new Uint8Array(app.memory.buffer,ptr,data.length).set(data);
      return [ptr,data.length];
    }
    let atlas, normal=null, metallicRoughness=null, emissive=null, linear = studio || paint;
    if (cooked) {
      const files = await Promise.all(["manifest.json","mesh.bmas","clip.bmas","texture.bmas","material.json"].map(
        (file,i)=>bytes("./cooked/"+file,[4096,1<<20,1<<20,4194368,4096][i])));
      const offset = app.rig_cooked(...files.flatMap(stage),...destination);
      if (!offset) throw Error("Invalid cooked rig or texture");
      linear = !!new Uint32Array(app.memory.buffer,counts,4)[3];
      atlas = {width:1024,height:1024,rgba:files[3].subarray(offset)};
    } else {
      const args = [...stage(await bytes("./"+name+".glb",1<<20)), knight ? 50 : shell ? 0 : 11,...destination];
      if (!(morph ? app.rig_morph(...args,offsets,limit*lanes,curves,240) : knight ? (studio ? app.rig_smooth : app.rig_textured)(...args, 0.8) : app.rig_load(...args)))
        throw Error("Rig load failed");
      if (knight) atlas = {width:1024,height:1024,rgba:await bytes("./knight.rgba",4<<20)};
    }
    if (paint) {
      atlas.format="rgba8unorm-srgb";
      metallicRoughness={width:256,height:256,format:"rgba8unorm",rgba:await bytes("./metal-rough.rgba",256*256*4)};
      emissive={width:256,height:256,format:"rgba8unorm-srgb",rgba:await bytes("./emissive.rgba",256*256*4)};
      normal={width:64,height:64,rgba:await bytes("./detail.rgba",16384)};
    }
    if (studio && params.has("bgra")) {
      atlas.format = "bgra8unorm";
      const bytes = atlas.rgba;
      for (let i=0; i<bytes.length; i+=4) {
        const red = bytes[i];
        bytes[i] = bytes[i+2];
        bytes[i+2] = red;
      }
    }
    if (shell && params.get("lod") === "1") {
      if (!app.rig_preview(bind, limit, indices, 65536, counts, 3)) throw Error("LOD rejected");
      document.querySelector("header").lastChild.textContent = "Flex study / LOD 1";
    }
    const [nv, ni, nj] = new Uint32Array(app.memory.buffer, counts, 3);
    const vertices = alloc(((gpu ? 0 : nv*50)+4)*16), joints = alloc(gpu ? 50*nj*48 : 48);
    const lighting = studio ? alloc(3232) : paint ? alloc(544) : 0;
    const air=paint ? alloc(592) : 0;
    const local=paint ? alloc(1360) : 0;
    const spot=paint ? alloc(1376) : 0;
    const exact=paint && params.has("exact");
    const full=exact ? alloc(12896) : 0;
    const receiver=paint ? alloc(2944) : 0;
    let flags = paint ? (params.has("fog") ? 64 : 0)+(params.has("many") ? 35584 : params.has("spot") ? 2816 : params.has("lamps") ? 768 : 0) : 7;
    cache = litCache(device, 1);
    const shader = await litShader();
    const open = initialLimit => litTarget(canvas, device, shader,
      new Uint32Array(app.memory.buffer, indices, ni+6), nv, 50, ni, 4, {
        frames: directions, normal, metallicRoughness, emissive,
        morph: morph ? new Float32Array(app.memory.buffer,offsets,nv*lanes) : null,
        smooth: studio, filter: linear ? "linear" : "nearest",
        cull: params.get("cull") ?? "none", blend: params.get("blend") ?? "over",
        address: params.has("bgra") ? "repeat" : "clamp-to-edge",
        overlay: params.has("overlay"),
        shadowSize, spotShadow:paint, fullLights:exact, atlas, cache, revision: "scene", initialLimit, frameLimit: 9<<20,
        joints: gpu ? nj : 0, bind: new Uint8Array(app.memory.buffer, bind, nv*48),
      });
    target = await open(6<<20);
    if (params.has("probe")) {
      if (!target.initialBytes || cache.evict("scene")) throw Error("Cache ownership");
      target.close();
      target = await open(0);
      if (target.initialBytes) throw Error("Repeated mesh transfer");
    }
    device.addEventListener("uncapturederror", e => close(e.error), options);
    device.lost.then(close);
    window.addEventListener("pagehide", () => close(), {once:true,...options});
    let count = 1, pan = 0, x = 0.36, tick = 0, playing = true, shadows = true;
    const buttons = document.querySelectorAll("button");
    for (const b of buttons) b.setAttribute("aria-pressed", String(b===buttons[0]));
    for (const button of buttons) button.addEventListener("click", () => {
      count = Number(button.textContent);
      status();
      for (const b of buttons) b.setAttribute("aria-pressed", String(b === button));
    }, options);
    const status = () => {
      if (paint) document.querySelector("header").lastChild.textContent=flags>=256 ?
        (flags>=32768 ? "C sources "+(flags&65536?256:64)+" / I "+((flags&131072) && count===1?"ranges":"global")+" / L budget " :
         flags>=2048 ? "Spot / C sources · Y flip · D mask · U shadow · " : "KayKit / Local lights · ")+[0,1,4,8,16][((flags>>8)&7)-1] : "KayKit / Materials";
      if (flags&262144) document.querySelector("header").lastChild.textContent=
        "All "+(flags&65536?256:64)+" lights · A budget · C sources";
      label.textContent = (playing ? "Move to orbit · Click to scrub" : "Move to scrub · Click to play") +
        (exact ? " · A all lights" : "") + (paint ? " · F mist · H haze · L lights · T spot · R rebuild" : "") + (gpu ? " · GPU skin" : " · CPU skin") + " · S shadows " + (shadows ? "on" : "off") + " · " + (adapter.info.architecture || adapter.info.vendor);
    };
    canvas.addEventListener("click", () => { playing = !playing; status(); }, options);
    canvas.addEventListener("pointermove", e => {
      if (playing) x = 2 * e.clientX / canvas.clientWidth - 1;
      else tick = Math.floor(frames * e.clientX / canvas.clientWidth);
    }, options);
    window.addEventListener("keydown", e => {
      if (e.code === "ArrowLeft") pan = Math.max(-12, pan-1);
      if (e.code === "ArrowRight") pan = Math.min(12, pan+1);
      if (studio && !e.repeat) flags ^= ({KeyD:1, KeyP:2, KeyT:4}[e.code] ?? 0);
      if (paint && !e.repeat && e.code==="KeyR") {
        close();
        label.textContent="Loading";
        session();
        return;
      }
      if (paint && !e.repeat) {
        if (e.code==="KeyT") flags=(flags&255)|(flags>=2048 ? 0 : 2816);
        if (flags>=2048) {
          if (exact && flags>=32768 && e.code==="KeyA") flags^=262144;
          if (flags>=32768 && !(flags&262144) && e.code==="KeyI") flags^=131072;
          if (e.code==="KeyC") flags=(flags&32767)|(flags&65536?0:flags&32768?(flags&262144)|65536:32768);
          flags ^= ({KeyY:4096, KeyD:8192, KeyU:16384}[e.code] ?? 0);
          if (e.code==="KeyL") flags=(flags&~1792)|({2:3,3:5,5:2}[(flags>>8)&7]<<8);
        } else if (e.code==="KeyL") flags=(flags+256)%1536;
        status();
      }
      if (paint && !e.repeat && e.code==="KeyF") flags=(flags&~128)^64;
      if (paint && !e.repeat && e.code==="KeyH") flags=(flags&~64)^128;
      if (paint && !e.repeat) flags ^= ({KeyN:1,KeyM:2,KeyG:4,KeyE:8,KeyB:16,KeyQ:32}[e.code] ?? 0);
      if (e.code === "Home") pan = 0;
      if (e.code === "KeyS" && !e.repeat) { shadows = !shadows; status(); }
    }, options);
    if (morph) window.addEventListener("keydown", async e => {
      if (e.code !== "KeyV" || e.repeat || playing) return;
      try {
        const snapshot = await target.readVertices(nv*50*(directions ? 48 : 16),directions);
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([snapshot]));
        a.download = "vertices.bin";
        a.click();
        setTimeout(()=>URL.revokeObjectURL(a.href),1000);
      } catch (error) { label.textContent=error.message; }
    },options);
    status();
    const incremental=gpu && !studio && !morph && !params.has("full");
    let previous=null, lastFrame=null, probeRedraw=false;
    function pump(ms) {
      try {
        if (playing) tick = Math.floor(ms * 0.06) % frames;
        const w = canvas.clientWidth, h = canvas.clientHeight, n = (gpu ? 0 : nv * count) + 4;
        // A high refresh display can repeat a simulation step. No GPU work
        // is needed until an input, pose, camera or viewport changes.
        const key=playing && !incremental ? null : [w,h,tick,count,x,pan,shadows,flags].join("/");
        if (key!==null && lastFrame===key) {
          if (probeRedraw) {
            target.redraw(new Uint8Array(app.memory.buffer,view,64));
            probeRedraw=false;
          }
          request=requestAnimationFrame(pump);
          return;
        }
        lastFrame=null;
        const args = [bind, nv, poses, frames*nj, vertices, n, view, 1, joints, gpu ? 50*nj : 1, tick, count, w, h, x, shadows, gpu, pan];
        if (morph ? app.rig_morph_batch(...args,curves,240,weights,100) : app.rig_batch(...args)) {
          let bytes = paint ? app.rig_finish(view,1,lighting,1,flags) : studio ? app.rig_lights(view,1,lighting,1,tick,flags) : 112;
          const fog=paint && (flags&192);
          const lamps=paint && flags>=256;
          const projected=paint && flags>=2048 && !(flags&16384);
          const grouped=paint && (flags&131072) && count===1;
          if (flags&262144) {
            if (!bytes || !(bytes=app.rig_full(lighting,1,full,1,flags))) throw Error("Invalid full light frame");
          } else if (grouped) {
            if (!bytes || !(bytes=app.rig_receivers(lighting,1,receiver,1,flags))) throw Error("Invalid receiver lights");
          } else if (lamps) {
            if (!bytes || !(bytes=app.rig_lamps(lighting,1,local,1,flags))) throw Error("Invalid lamps");
            if (projected && !(bytes=app.rig_spot(local,1,spot,1,flags))) throw Error("Invalid spotlight");
          } else if (fog) {
            if (!bytes || !(bytes=app.rig_fog(lighting,1,air,1,flags))) throw Error("Invalid atmosphere");
          }
          const mem = app.memory.buffer;
          if (directions && !paint) new Float32Array(mem,view+92,1)[0]=2;
          const visible = new Uint32Array(mem, view + 100, 1)[0];
          // With every actor visible, tick determines the complete palette
          // and count determines the fixed floor and directional light.
          const transforms=gpu ? new Uint8Array(mem,joints,visible*nj*48) : null;
          const eligible=incremental && visible===count && w && h;
          const same=eligible && previous && previous.w===w && previous.h===h &&
            previous.count===count && previous.shadows===shadows;
          if (same && previous.tick===tick) target.redraw(new Uint8Array(mem,view,64));
          else if (same && previous.x===x && previous.pan===pan) target.repose(transforms);
          else target.submit(w, h, new Uint8Array(mem, flags&262144 ? full : grouped ? receiver : projected ? spot : lamps ? local : fog ? air : studio || paint ? lighting : view, bytes),
            new Uint8Array(mem, vertices, ((gpu ? 0 : visible*nv)+4)*16),
            transforms,
            morph ? new Float32Array(mem,weights,visible*2) : null);
          previous=eligible ? {tick,count,w,h,x,pan,shadows} : null;
          if (w && h) {
            lastFrame=key;
            probeRedraw=!playing && params.has("probe");
          }
        } else if (w && h) throw Error("Skinning failed");
        request = requestAnimationFrame(pump);
      } catch (error) { close(error); }
    }
    request = requestAnimationFrame(pump);
  }
  start().catch(close);
}
session();
