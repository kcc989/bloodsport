import {drawList} from "./list.js";
import {postTarget} from "./post.js";

const canvas=document.querySelector("canvas"), status=document.querySelector("output");
const button=id=>document.getElementById(id);
const events=new AbortController(), options={signal:events.signal};
let ended=false,device,list,post,app,ids,live=false;
const allocations=[];
function stop(error) {
  if (ended) return;
  ended=true;
  events.abort();
  if (live) app.lab_close(ids,6);
  for (const [ptr,size] of allocations) app.blood_free(ptr,size);
  post?.close();
  list?.close();
  device?.destroy();
  if (error) {status.textContent=error.message; console.error(error);}
}
const load=async (name,env={})=>{
  const {instance}=await WebAssembly.instantiateStreaming(fetch(name),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
};
async function main() {
  app=await load("app.wasm",await load("solver.wasm"));
  const bytes=await (await fetch("cube.glb")).arrayBuffer();
  function alloc(size) {
    const ptr=app.blood_alloc(size,16)>>>0;
    if (!ptr) throw Error("Memory limit");
    allocations.push([ptr,size]);
    return ptr;
  }
  const f=(p,n)=>new Float32Array(app.memory.buffer,p,n);
  const u=(p,n)=>new Uint32Array(app.memory.buffer,p,n);
  const src=alloc(bytes.byteLength), xyz=alloc(360), ix=alloc(240), colors=alloc(112);
  const pass=alloc(96), draws=alloc(512), lines=alloc(1152), data=alloc(328);
  ids=alloc(24);
  u(ids,6).fill(0);
  new Uint8Array(app.memory.buffer,src,bytes.byteLength).set(new Uint8Array(bytes));
  if (!app.map_setup(src,bytes.byteLength,xyz,90,ix,60,colors,7) || app.lab_scene(data,328)!==328)
    throw Error("Invalid geometry or BPSC scene");
  const adapter=await navigator.gpu.requestAdapter();
  if (!adapter) throw Error("No adapter");
  device=await adapter.requestDevice();
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  list=await drawList(device,await (await fetch("list.wgsl")).text(),"rgba8unorm",8);
  post=await postTarget(device,format,await (await fetch("edges.wgsl")).text(),["plain","contour"]);
  const target=list.target();
  const meshes=[list.mesh(f(xyz,72),u(ix,36)),list.mesh(f(xyz+288,18),u(ix+144,24)),list.lines(96)];
  const paints=Array.from({length:7},(_,i)=>list.material(f(colors+16*i,4)));
  let playing=false,dirty=true,wire=true,fx=true,tick=0,pending=0,orbit=0,click=null;
  let previous=0,debt=0,width=0,height=0;
  function play(value) {
    playing=value;
    button("play").textContent=value ? "Pause" : "Play";
    debt=0;
  }
  function reset() {
    if (live && !app.lab_close(ids,6)) throw Error("Close failed");
    live=!!app.lab_open(data,328,ids,6);
    if (!live) throw Error("BPSC load failed");
    tick=pending=orbit=0;
    dirty=true;
    click=null;
    play(false);
  }
  reset();
  device.addEventListener("uncapturederror",e=>stop(e.error),options);
  device.lost.then(()=>stop(Error("Device lost. Reload to restart.")));
  window.addEventListener("pagehide",e=>{if (!e.persisted) stop();},options);
  const bind=(id,fn)=>button(id).addEventListener("click",()=>{
    try {fn(); dirty=true;} catch(error) {stop(error);}
  },options);
  bind("play",()=>play(!playing));
  bind("step",()=>{play(false);pending=Math.min(pending+1,8);});
  bind("reset",reset);
  bind("wire",()=>button("wire").setAttribute("aria-pressed",String(wire=!wire)));
  bind("fx",()=>button("fx").setAttribute("aria-pressed",String(fx=!fx)));
  button("save").addEventListener("click",async()=>{
    button("save").disabled=true;
    try {
      const {width,height,rgba}=await post.read(32<<20);
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([rgba]));
      a.download="scene-"+width+"x"+height+".rgba";
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    } catch(error) {status.textContent=error.message;}
    finally {button("save").disabled=false;}
  },options);
  canvas.addEventListener("click",e=>{
    click=[e.offsetX/canvas.clientWidth,e.offsetY/canvas.clientHeight];
    dirty=true;
  },options);
  window.addEventListener("keydown",e=>{
    if (e.code==="ArrowLeft" || e.code==="ArrowRight") {
      orbit=Math.max(-1,Math.min(1,orbit+(e.code==="ArrowLeft" ? -0.25 : 0.25)));
      dirty=true;
    }
  },options);
  function frame(ms) {
    if (ended) return;
    try {
      const w=canvas.clientWidth,h=canvas.clientHeight;
      if (w && h && !document.hidden) {
        if (width!==w || height!==h) {
          post.resize(w,h);
          target.resize(w,h);
          canvas.width=width=w; canvas.height=height=h;
          context.configure({device,format});
          dirty=true;
        }
        if (playing) {
          debt+=Math.min(ms-previous,100)*0.06;
          pending=Math.floor(debt);
          debt-=pending;
        }
        if (dirty || pending) {
          const n=app.lab_frame(ids,6,pass,1,draws,8,lines,288,w,h,orbit,pending,!!click,
            (click?.[0]??0)*w,(click?.[1]??0)*h,wire);
          if (n!==(wire ? 8 : 7)) throw Error("Frame rejected");
          const batch=u(draws,n*16);
          const count=wire ? batch[7*16+3] : 0;
          if (wire) meshes[2].update(f(lines,count*3));
          const enc=device.createCommandEncoder();
          list.encode(enc,target,post.view,f(pass,24),batch,meshes,paints);
          post.encode(enc,context.getCurrentTexture().createView(),Number(fx));
          device.queue.submit([enc.finish()]);
          tick+=pending;
          click=null; pending=0; dirty=false;
          status.textContent="Tick "+tick+" · Pick "+u(ids,6)[5]+" · "+count/2+" segments";
        }
      }
      previous=ms;
      requestAnimationFrame(frame);
    } catch(error) {stop(error);}
  }
  requestAnimationFrame(frame);
}
main().catch(stop);
