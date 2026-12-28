import {litTarget,litShader} from "./lit.js";

const output=document.querySelector("output"), canvas=document.querySelector("canvas");
const buttons=[...document.querySelectorAll("button")];
const cases=[[50,50],[50,0],[200,20],[1000,50]];
const live=new URLSearchParams(location.search).has("live");
const blocks=[];
let key=0n, previous=0, age=0;
if (live) {
  buttons[1].hidden=buttons[3].hidden=true;
  buttons[2].textContent="Sparse 200";
  document.querySelector("h2").textContent="KayKit / Continuous blend";
  document.querySelector("label").hidden=false;
  document.querySelector("main p").textContent="Toggle cycles between filtered, adaptive and full submission. The slider changes the camera and blend.";
}
let device, target, app, current=2, tick=0, enabled=1;
function close() {
  target?.close();
  if (key) { app.rig_dynamic_close(key); key=0n; }
  for (const [p,n] of blocks.splice(0)) app.blood_free(p,n);
  device?.destroy();
}
function fail(error) {
  output.textContent=error.message;
  window.failure=error.message;
  close();
}
async function start() {
  const adapter=await navigator.gpu.requestAdapter();
  const pixels=new URLSearchParams(location.search).has("pixels") && !live;
  const moving=pixels || new URLSearchParams(location.search).has("moving") && !live;
  const dense=moving || new URLSearchParams(location.search).has("dense") && !live;
  const timing=dense && location.search.includes("probe") && adapter.features.has("timestamp-query");
  device=await adapter.requestDevice({requiredFeatures:timing?["timestamp-query"]:[]});
  device.onuncapturederror=e=>fail(e.error);
  const {instance}=await WebAssembly.instantiateStreaming(fetch("./rig.wasm"));
  app=instance.exports;
  app.__wasm_call_ctors?.();
  function alloc(bytes) {
    const p=app.blood_alloc(bytes,16)>>>0;
    if (!p) throw Error("Allocation failed");
    blocks.push([p,bytes]);
    return p;
  }
  const bytes=(p,n)=>new Uint8Array(app.memory.buffer,p,n);
  const floats=(p,n)=>new Float32Array(app.memory.buffer,p,n);
  const words=(p,n)=>new Uint32Array(app.memory.buffer,p,n);
  const model=new Uint8Array(await (await fetch("./morph.glb")).arrayBuffer());
  const data=alloc(model.length), bind=alloc(3716*48), poses=alloc(120*41*48);
  const indices=alloc(12450*4), counts=alloc(12), offsets=alloc(3716*6*4), curves=alloc(960);
  const phases=alloc(120*16), bounds=alloc(1000*16), ids=alloc(4000), view=alloc(112);
  const vertices=alloc(64), joints=alloc(41000*48), weights=alloc(8000);
  bytes(data,model.length).set(model);
  if (!app.rig_morph(data,model.length,50,bind,3716,poses,4920,indices,12450,counts,3,offsets,22296,curves,240) ||
      words(counts,3).join("/")!=="3716/12444/41" ||
      !app.rig_morph_batch(bind,3716,poses,4920,vertices,4,view,1,joints,41000,0,1,384,216,0,1,1,0,curves,240,weights,2000))
    throw Error("Invalid Knight fixture");
  const stats=alloc(8);
  let list=words(indices,12450);
  if (live) {
    key=app.rig_dynamic_open(data,model.length);
    if (!key) throw Error("Invalid skin envelope");
  }
  if (live || pixels) {
    const coarse=new Uint32Array(await (await fetch("./coarse.bin")).arrayBuffer());
    if (coarse.length!==6213) throw Error("Missing index LOD");
    list=new Uint32Array(12450+coarse.length);
    list.set(words(indices,12444));
    list.set(coarse,12444);
    list.set(words(indices+12444*4,6),12444+coarse.length);
  }
  const before=performance.now();
  if (!live && !app.rig_bounds(data,model.length,phases,120)) throw Error("Bounds bake failed");
  if (!live) console.log("bounds_ms",performance.now()-before,adapter.info.architecture);
  const rgba=new Uint8Array(await (await fetch("./knight.rgba")).arrayBuffer());
  target=await litTarget(canvas,device,await litShader(),list,3716,live?200:moving?1001:1000,list.length-6,4,{
    bind:bytes(bind,3716*48),joints:41,morph:floats(offsets,22296),shadowSize:512,
    atlas:{width:1024,height:1024,rgba},initialLimit:6<<20,frameLimit:2<<20});
  if (dense) {
    const {densePage}=await import("./dense.js");
    const stream=moving ? alloc(16064) : 0;
    const history=pixels ? alloc(4000) : 0;
    let lastCount=0;
    return densePage(device,target,(total,near,pose,share,distance)=>{
      if (pixels && lastCount!==total) {
        words(history,1000).fill(0);
        lastCount=total;
      }
      if (moving) {
        const count=app.rig_moving(poses,4920,curves,240,phases,120,bounds,1000,ids,1000,
          joints,41000,weights,2000,view,1,stream,1000,total,near,pose,Number(pixels || share));
        if (!count) throw Error("Bad placement list");
        const n=words(view+100,1)[0];
        let lod=null;
        if (pixels) {
          const split=app.rig_detail(view,1,stream,count,history,count,distance);
          if (!split || split>count+1) throw Error("Bad detail selection");
          lod={fineIndices:12444,fineInstances:share?split-1:count,fineShadows:true};
        }
        bytes(stream+16*count,64).set(bytes(vertices,64));
        return [384,216,bytes(view,112),bytes(stream,16*count+64),bytes(joints,n*41*48),floats(weights,2*n),lod];
      }
      if (!app.rig_compact(poses,4920,curves,240,phases,120,bounds,1000,ids,1000,
          joints,41000,weights,2000,view,1,total,near,pose,1)) throw Error("Bad crowd");
      const n=words(view+100,1)[0];
      return [384,216,bytes(view,112),bytes(vertices,64),bytes(joints,n*41*48),floats(weights,2*n)];
    },()=>bytes(view,64),close,moving,pixels);
  }
  async function frame(index,compact,phase,verify=false) {
    const [count,nearby]=cases[index];
    const start=performance.now();
    if (live) {
      if (!app.rig_dynamic(key,bounds,1000,ids,1000,joints,41000,weights,2000,view,1,
          stats,2,count,nearby,phase,compact,previous,Number(age%8===0))) throw Error("Invalid blend");
    } else if (!app.rig_compact(poses,4920,curves,240,phases,120,bounds,1000,ids,1000,
        joints,41000,weights,2000,view,1,count,nearby,phase,compact)) throw Error("Bad scene");
    const ready=performance.now();
    const n=words(view+100,1)[0];
    const [fine,filtered]=words(stats,2);
    if (compact===3) { previous=n; age++; }
    const args=[384,216,bytes(view,112),bytes(vertices,64),bytes(joints,n*41*48),floats(weights,2*n)];
    if (live && verify && !compact) {
      try {
        target.submit(...args,{fineIndices:12445,fineInstances:fine});
        throw Error("Invalid LOD accepted");
      } catch (error) { if (!(error instanceof RangeError)) throw error; }
    }
    target.submit(...args,live ? {fineIndices:12444,fineInstances:fine} : null);
    await device.queue.onSubmittedWorkDone();
    const elapsed=performance.now()-start;
    if (verify && !compact) {
      const points=new Float32Array((await target.readVertices(64<<20)).buffer);
      const spheres=floats(bounds,4*n);
      for(let i=0;i<n;i++) for(let j=0;j<3716;j++) {
        const p=(i*3716+j)*4, b=i*4;
        const d=(points[p]-spheres[b])**2+(points[p+1]-spheres[b+1])**2+(points[p+2]-spheres[b+2])**2;
        if (!(d<=spheres[b+3]**2)) throw Error("Escaped bound at "+i+"/"+j);
      }
    }
    output.textContent=n+" / "+count+" submitted · "+elapsed.toFixed(2)+" ms through queue completion";
    if (live) output.textContent+=" · "+fine+" detailed · "+(compact===3?"adaptive ":"")+(filtered?"filtered":"full");
    return live ? [n,fine,filtered,ready-start,elapsed] : [n,ready-start,elapsed];
  }
  async function render() {
    buttons.forEach(b=>b.disabled=true);
    document.querySelector('input').disabled=true;
    try { await frame(current,enabled,tick); }
    catch(error) { fail(error); }
    finally { buttons.forEach(b=>b.disabled=false); document.querySelector('input').disabled=false; }
  }
  buttons.forEach((button,i)=>button.onclick=()=>{
    if (i<4) { current=i; age=0; }
    else if (i===4) enabled=live ? [1,3,0,0][enabled] : enabled^1;
    else if (live) { tick=(tick+0.13)%1; document.querySelector("input").value=tick; }
    else tick+=23;
    render();
  });
  document.querySelector("input").onchange=e=>{tick=Number(e.target.value);render();};
  window.addEventListener("pagehide",close,{once:true});
  if (!location.search.includes("probe")) await render();
  window.frame=frame;
}
start().catch(fail);
