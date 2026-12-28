import {commandDevice} from "./commands.js";
const canvas=document.querySelector("canvas"),status=document.querySelector("output");
const clock=document.querySelector("#time"),play=document.querySelector("#play");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [caster,shadow,decal,silk,particles,encode]=await Promise.all(
    ["caster","shadow","decal","silk","particles","encode"].map(async name=>(await fetch(name+".wgsl")).text()));
  const sources=[caster,[shadow,decal,silk].join("\n"),particles,shadow+"\n"+encode];
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const l=device.limits;
  if (l.maxTextureDimension2D<512 || l.maxSampledTexturesPerShaderStage<2 || !l.maxSamplersPerShaderStage ||
      !l.maxUniformBuffersPerShaderStage || l.maxComputeInvocationsPerWorkgroup<128 ||
      l.maxComputeWorkgroupSizeX<128 || l.maxComputeWorkgroupStorageSize<512 ||
      l.maxStorageBuffersPerShaderStage<3 || l.maxStorageBufferBindingSize<8192 || l.maxBindingsPerBindGroup<4)
    throw Error("Insufficient particle limits");
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,sources,true);
  const ops=app.blood_alloc(1024,16)>>>0,data=app.blood_alloc(8256,16)>>>0;
  if (!ops || !data) throw Error("Missing particle storage");
  let x=256,y=280,flags=15,released=false,raf=0,start;
  const plan=phase=>app.silk_plan(ops,32,data,2064,phase,+clock.value,x,y,flags);
  const ready=await commands.submitChecked(ops,plan(0),data,8256,null);
  if (!ready.ok) {
    console.error(ready.diagnostics);
    throw Error(ready.message);
  }
  function draw() {
    const n=plan(1);
    if (!n || !commands.submit(ops,n,data,8256,context.getCurrentTexture().createView(),512,320))
      throw Error("Particle frame rejected");
    status.textContent=clock.value+" ms · "+x+","+y+" · "+commands.live+" resources";
  }
  function pause() {
    cancelAnimationFrame(raf);
    raf=0;
    play.textContent="Play";
  }
  function tick(now) {
    clock.value=Math.floor(now-start)%3001;
    draw();
    raf=requestAnimationFrame(tick);
  }
  function buttons() {
    for(const button of document.querySelectorAll("[data-flag]"))
      button.setAttribute("aria-pressed",!!(flags&+button.dataset.flag));
  }
  device.onuncapturederror=e=>{pause();status.textContent=e.error.message;console.error(e.error);};
  play.onclick=()=>{
    if(raf) return pause();
    start=performance.now()-Number(clock.value);
    play.textContent="Pause";
    raf=requestAnimationFrame(tick);
  };
  canvas.onclick=e=>{
    x=Math.max(0,Math.min(511,Math.floor(e.offsetX*512/canvas.clientWidth)));
    y=Math.max(0,Math.min(319,Math.floor(e.offsetY*320/canvas.clientHeight)));
    draw();
  };
  clock.oninput=()=>{pause();draw();};
  document.querySelector("#reset").onclick=()=>{pause();clock.value=1100;x=256;y=280;flags=15;buttons();draw();};
  for(const button of document.querySelectorAll("[data-flag]"))
    button.onclick=()=>{flags^=+button.dataset.flag;buttons();draw();};
  document.querySelector("#save").onclick=async()=>{
    pause();
    document.querySelector("main").inert=true;
    try {
      const args=await commands.readBuffer(12,0,16,16);
      const count=new Uint32Array(args.buffer)[1];
      const visible=count?await commands.readBuffer(11,0,count*64,8192):new Uint8Array();
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([args,visible]));
      a.download="silk.bin";
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    } finally {document.querySelector("main").inert=false;}
  };
  window.addEventListener("pagehide",e=>{
    pause();
    if(e.persisted || released) return;
    released=true;
    if(!commands.submit(ops,plan(2),data,0,null) || commands.live) throw Error("Leaked particles");
    commands.close();
    app.blood_free(ops,1024);
    app.blood_free(data,8256);
    device.destroy();
  });
  buttons();
  draw();
}
run().catch(error=>{status.textContent=error.message;console.error(error);});
