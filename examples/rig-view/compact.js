import {litTarget,litShader} from "./lit.js";

const output=document.querySelector("output"), canvas=document.querySelector("canvas");
const buttons=[...document.querySelectorAll("button")];
const cases=[[50,50],[50,0],[200,20],[1000,50]];
const blocks=[];
let device, target, app, current=2, tick=0, enabled=1;
function close() {
  target?.close();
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
  device=await adapter.requestDevice();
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
  const before=performance.now();
  if (!app.rig_bounds(data,model.length,phases,120)) throw Error("Bounds bake failed");
  console.log("bounds_ms",performance.now()-before,adapter.info.architecture);
  const rgba=new Uint8Array(await (await fetch("./knight.rgba")).arrayBuffer());
  target=await litTarget(canvas,device,await litShader(),words(indices,12450),3716,1000,12444,4,{
    bind:bytes(bind,3716*48),joints:41,morph:floats(offsets,22296),shadowSize:512,
    atlas:{width:1024,height:1024,rgba},initialLimit:6<<20,frameLimit:2<<20});
  async function frame(index,compact,phase,verify=false) {
    const [count,nearby]=cases[index];
    const start=performance.now();
    if (!app.rig_compact(poses,4920,curves,240,phases,120,bounds,1000,ids,1000,
        joints,41000,weights,2000,view,1,count,nearby,phase,compact)) throw Error("Bad scene");
    const ready=performance.now();
    const n=words(view+100,1)[0];
    target.submit(384,216,bytes(view,112),bytes(vertices,64),bytes(joints,n*41*48),floats(weights,2*n));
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
    return [n,ready-start,elapsed];
  }
  async function render() {
    buttons.forEach(b=>b.disabled=true);
    try { await frame(current,enabled,tick); }
    catch(error) { fail(error); }
    finally { buttons.forEach(b=>b.disabled=false); }
  }
  buttons.forEach((button,i)=>button.onclick=()=>{
    if (i<4) current=i;
    else if (i===4) enabled^=1;
    else tick+=23;
    render();
  });
  window.addEventListener("pagehide",close,{once:true});
  if (!location.search.includes("probe")) await render();
  window.frame=frame;
}
start().catch(fail);
