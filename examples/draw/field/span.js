import {commandDevice} from "./commands.js";
const output=document.querySelector("output");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [city,scene,filter,transfer,encode]=await Promise.all(
    ["city","span","edge_aa","shadow","encode"].map(async name=>(await fetch(name+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const l=device.limits;
  if(l.maxTextureDimension2D<640 || !l.maxSampledTexturesPerShaderStage ||
     !l.maxUniformBuffersPerShaderStage || l.maxColorAttachmentBytesPerSample<8 || l.maxBindingsPerBindGroup<2) {
    device.destroy();
    throw Error("Insufficient filter limits");
  }
  const context=document.querySelector("canvas").getContext("webgpu");
  const format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,[city+scene,filter,transfer+encode],true);
  const ops=app.blood_alloc(512,16)>>>0,data=app.blood_alloc(32,16)>>>0;
  const [chart,mode]=document.querySelectorAll("select");
  const [strength,threshold,preserve]=document.querySelectorAll("input");
  let ready=false,closed=false,previous;
  const plan=phase=>app.span_plan(ops,16,data,8,phase,+chart.value,+mode.value,+strength.value,+threshold.value,+preserve.value);
  function close() {
    if(closed) return;
    closed=true;
    const released=!ready || (commands.submit(ops,plan(3),data,0,null) && commands.live===0);
    commands.close();
    if(ops) app.blood_free(ops,512);
    if(data) app.blood_free(data,32);
    context.unconfigure();
    device.destroy();
    if(!released) throw Error("Span release failed");
  }
  try {
    if(!ops || !data) throw Error("Missing command storage");
    const result=await commands.submitChecked(ops,plan(0),data,32,null);
    if(!result.ok) throw Error(result.message+JSON.stringify(result.diagnostics));
    ready=true;
    function draw() {
      const key=chart.value+"/"+(mode.value==="2");
      const phase=key===previous && mode.value!=="2"?2:1;
      if(!commands.submit(ops,plan(phase),data,32,context.getCurrentTexture().createView(),640,384))
        throw Error("Span frame rejected");
      previous=key;
      const active=mode.value==="1";
      for(const e of [strength,threshold,preserve]) e.disabled=!active;
      const label=active?strength.value+"% · "+threshold.value/100+" threshold · "+preserve.value+"% preserve":
        mode.selectedOptions[0].textContent;
      output.textContent=label+" · "+commands.live+" resources";
    }
    device.onuncapturederror=e=>{output.textContent=e.error.message;console.error(e.error);};
    window.addEventListener("pagehide",e=>{if(!e.persisted) close();});
    chart.onchange=mode.onchange=strength.oninput=threshold.oninput=preserve.oninput=draw;
    document.querySelector("#reset").onclick=()=>{
      chart.value=0;mode.value=1;strength.value=100;threshold.value=3;preserve.value=50;
      draw();
    };
    draw();
    if(location.search==="?measure") {
      const main=document.querySelector("main"),samples=[];
      main.inert=true;
      for(const state of [0,1]) {
        mode.value=state;
        const batch=[];
        for(let i=0;i<11;i++) {
          const start=performance.now();
          draw();
          await device.queue.onSubmittedWorkDone();
          if(i) batch.push(performance.now()-start);
        }
        samples.push(batch);
      }
      main.inert=false;
      window.timings=samples;
    }
  } catch(error) {close();throw error;}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
