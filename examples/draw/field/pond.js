import {commandDevice} from "./commands.js";
const output=document.querySelector("output");
async function run() {
  const canvas=document.querySelector("canvas"),main=document.querySelector("main");
  const params=new URLSearchParams(location.search);
  const scale=params.has("small")?1:2;
  canvas.width=320*scale;
  canvas.height=192*scale;
  if(scale===1) {
    const link=document.querySelector("a");
    link.href="pond.html";link.textContent="640 px";
  }
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [scene,selection,transfer,encode]=await Promise.all(
    ["pond","selection","shadow","encode"].map(async name=>(await fetch(name+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const l=device.limits;
  if(l.maxTextureDimension2D<canvas.width || l.maxSampledTexturesPerShaderStage<3 ||
     !l.maxUniformBuffersPerShaderStage || l.maxColorAttachmentBytesPerSample<16 ||
     l.maxBindingsPerBindGroup<4 || l.maxColorAttachments<2) {
    device.destroy();
    throw Error("Insufficient color or ID attachment limits");
  }
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,[scene,selection,transfer+encode],true);
  const ops=app.blood_alloc(640,16)>>>0,data=app.blood_alloc(64,16)>>>0;
  const radius=document.querySelector("#radius"),theme=document.querySelector("#theme"),cross=document.querySelector("#cross");
  let ready=false,closed=false,pose=0,selected=0x120101,ids;
  const plan=phase=>app.pond_plan(ops,20,data,16,phase,scale,pose,selected,+radius.value,+theme.value);
  function close() {
    if(closed) return;
    closed=true;
    const released=!ready || (commands.submit(ops,plan(3),data,0,null) && commands.live===0);
    ids=null;
    commands.close();
    if(ops) app.blood_free(ops,640);
    if(data) app.blood_free(data,64);
    context.unconfigure();
    device.destroy();
    if(!released) throw Error("Pond release failed");
  }
  try {
    if(!ops || !data) throw Error("Missing command storage");
    const result=await commands.submitChecked(ops,plan(0),data,64,null);
    if(!result.ok) throw Error(result.message+JSON.stringify(result.diagnostics));
    ready=true;
    function draw(phase) {
      if(phase===1) ids=null;
      if(!commands.submit(ops,plan(phase),data,64,context.getCurrentTexture().createView(),canvas.width,canvas.height))
        throw Error("Pond frame rejected");
      const id=selected?selected.toString(16).padStart(6,"0"):"none";
      output.textContent="ID "+id+" · "+radius.value+" px · "+commands.live+" resources";
      cross.setAttribute("aria-pressed",!!pose);
    }
    device.onuncapturederror=e=>{output.textContent=e.error.message;console.error(e.error);};
    let pending;
    window.addEventListener("pagehide",e=>{
      if(!e.persisted) {
        if(pending) pending.finally(close);
        else close();
      }
    });
    canvas.onclick=async e=>{
      const x=Math.floor(e.offsetX*canvas.width/canvas.clientWidth);
      const y=Math.floor(e.offsetY*canvas.height/canvas.clientHeight);
      if(x<0 || y<0 || x>=canvas.width || y>=canvas.height || pending) return;
      main.inert=true;
      try {
        if(!ids) {
          pending=commands.read(3,4*canvas.width*canvas.height);
          ids=(await pending).rgba;
        }
        const i=4*(x+y*canvas.width);
        selected=ids[i]|ids[i+1]<<8|ids[i+2]<<16;
        draw(2);
      } finally {pending=null;main.inert=false;}
    };
    theme.onchange=radius.oninput=()=>draw(2);
    cross.onclick=()=>{pose^=1;draw(1);};
    document.querySelector("#clear").onclick=()=>{selected=0;draw(2);};
    document.querySelector("#reset").onclick=()=>{
      selected=0x120101;radius.value=3;pose=0;theme.value=0;draw(1);
    };
    draw(1);
    if(params.has("measure")) {
      main.inert=true;
      const samples=[];
      for(let i=0;i<11;i++) {
        const start=performance.now();
        draw(2);
        await device.queue.onSubmittedWorkDone();
        if(i) samples.push(performance.now()-start);
      }
      main.inert=false;
      window.timings=samples;
    }
  } catch(error) {close();throw error;}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
