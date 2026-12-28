import {commandDevice} from "./commands.js";
const output=document.querySelector("output");
async function run() {
  const canvas=document.querySelector("canvas"),main=document.querySelector("main");
  const mode=document.querySelector("#mode"),play=document.querySelector("#play");
  const size=document.querySelector("#size");
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [city,tram,scene,velocity,resolve,transfer,encode]=await Promise.all(
    ["city","tram","transit","velocity","temporal","shadow","encode"]
      .map(async name=>(await fetch(name+".wgsl")).text()));
  const sources=[city+tram+scene,tram+velocity,resolve,transfer+encode];
  const params=new URLSearchParams(location.search),flight=params.has("flight");
  if(flight) {
    sources.push(...await Promise.all(["paper","motion","arrows"].map(async name=>(await fetch(name+".wgsl")).text())));
    document.querySelector("strong").textContent="FLIGHT";
    document.title="Flight · Paired mesh poses";
    canvas.setAttribute("aria-label","Folded paper bird above the bridge");
    document.querySelector("p").textContent="Watch the wings. Frame 8 changes the mesh and resets history.";
    const link=document.querySelector("a");
    link.href="transit.html";
    link.textContent="Return to the tram →";
    const labels=["Current pose","Paired poses","No depth rejection","Motion vectors","Rigid only"];
    for(const option of mode.options) option.textContent=labels[+option.value];
  }
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const l=device.limits;
  if(l.maxTextureDimension2D<640 || l.maxSampledTexturesPerShaderStage<3 ||
     !l.maxUniformBuffersPerShaderStage || l.maxColorAttachmentBytesPerSample<8 || l.maxBindingsPerBindGroup<4) {
    device.destroy();
    throw Error("Insufficient temporal filter limits");
  }
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const ops=app.blood_alloc(1024,16)>>>0,data=app.blood_alloc(528,16)>>>0;
  let commands,scale=2,frame=0,ready=false,closed=false,raf=0;
  const plan=(phase,cut=0)=>(flight?app.flight_plan:app.transit_plan)(ops,32,data,132,phase,scale,frame,+mode.value,cut);
  function pause() {
    cancelAnimationFrame(raf);
    raf=0;
    play.textContent="Play";
  }
  function release() {
    const ok=!ready || (commands.submit(ops,plan(2),data,0,null) && commands.live===0);
    commands?.close();
    ready=false;
    if(!ok) throw Error("History release failed");
  }
  function close() {
    if(closed) return;
    closed=true;
    pause();
    try {release();}
    finally {
      if(ops) app.blood_free(ops,1024);
      if(data) app.blood_free(data,528);
      context.unconfigure();
      device.destroy();
    }
  }
  function draw(cut=0) {
    if(!commands.submit(ops,plan(1,cut),data,528,context.getCurrentTexture().createView(),canvas.width,canvas.height))
      throw Error("Transit frame rejected");
    output.textContent="Frame "+frame+" · "+canvas.width+" px · "+commands.live+" resources";
  }
  async function build(next) {
    pause();
    main.inert=true;
    release();
    scale=next;
    canvas.width=320*scale;
    canvas.height=192*scale;
    size.textContent=scale===2?"320 px":"640 px";
    commands=commandDevice(device,format,app,app.tile_validate,sources,true);
    const result=await commands.submitChecked(ops,plan(0),data,528,null);
    if(!result.ok) throw Error(result.message+JSON.stringify(result.diagnostics));
    ready=true;
    draw(1);
    main.inert=false;
  }
  function advance() {
    frame=(frame+1)%16;
    draw();
  }
  function tick() {
    advance();
    raf=requestAnimationFrame(tick);
  }
  function fail(error) {
    close();
    output.textContent=error.message;
    console.error(error);
  }
  try {
    if(!ops || !data) throw Error("Missing command storage");
    device.onuncapturederror=e=>fail(e.error);
    await build(2);
    window.addEventListener("pagehide",e=>{pause();if(!e.persisted) close();});
    play.onclick=()=>{
      if(raf) return pause();
      play.textContent="Pause";
      raf=requestAnimationFrame(tick);
    };
    document.querySelector("#step").onclick=()=>{pause();advance();};
    mode.onchange=document.querySelector("#restart").onclick=()=>{pause();frame=0;draw(1);};
    document.querySelector("#reset").onclick=()=>{pause();draw(1);};
    size.onclick=()=>build(3-scale).catch(fail);
    if(params.has("measure")) {
      const samples=[];
      main.inert=true;
      for(const state of [0,1]) {
        const batch=[];
        mode.value=state;
        for(frame=0;frame<16;frame++) {
          const start=performance.now();
          draw();
          await device.queue.onSubmittedWorkDone();
          if(frame%8) batch.push(performance.now()-start);
        }
        samples.push(batch);
      }
      frame=0;
      draw(1);
      main.inert=false;
      window.timings=samples;
    }
  } catch(error) {fail(error);}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
