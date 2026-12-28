import {commandDevice} from "./commands.js";

const output=document.querySelector("output");
async function start() {
  const main=document.querySelector("main"),mode=document.querySelector("select");
  const play=document.querySelector("#play"),canvas=document.querySelector("canvas");
  const {instance}=await WebAssembly.instantiateStreaming(fetch("stride.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [sky,poster,still,resolve,transfer,encode,metal,motion,debug]=await Promise.all(
    ["sky","poster","static","temporal","shadow","encode","metal","motion","vectors"]
      .map(async name=>(await fetch(name+".wgsl")).text()));
  const sources=[sky+poster,sky+still,resolve,transfer+encode,metal,motion,debug];
  const glb=new Uint8Array(await (await fetch("knight.glb")).arrayBuffer());
  const ops=app.blood_alloc(1024,16)>>>0,data=app.blood_alloc(89424,16)>>>0;
  const src=app.blood_alloc(glb.length,16)>>>0;
  if(!ops || !data || !src) throw Error("Allocation failed");
  new Uint8Array(app.memory.buffer,src,glb.length).set(glb);
  const key=app.stride_open(src,glb.length);
  if(!key) throw Error("Unexpected character data");
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  let device,commands,ready=false,closed=false,epoch=0,last=0,prior=0,frame=0,slot=0,timer=0;
  function plan(phase,reset=false) {
    return app.stride_plan(key,ops,32,data,22356,0,0,phase,frame,prior,epoch,reset?0:last,slot,+mode.value);
  }
  function pause() {
    clearInterval(timer);
    timer=0;
    play.textContent="Play";
  }
  function release() {
    const ok=!ready || (commands.submit(ops,plan(2),data,0,null) && commands.live===0);
    ready=false;
    commands?.close();
    commands=null;
    if(device) {
      device.onuncapturederror=null;
      context.unconfigure();
      device.destroy();
      device=null;
    }
    if(!ok) throw Error("Incomplete release");
  }
  function close() {
    if(closed) return;
    closed=true;
    pause();
    main.inert=true;
    try {release();}
    finally {
      app.stride_close(key);
      app.blood_free(src,glb.length);
      app.blood_free(data,89424);
      app.blood_free(ops,1024);
    }
  }
  function fail(error) {
    close();
    output.textContent=error.message;
    console.error(error);
  }
  function draw(reset=false) {
    const count=plan(1,reset);
    if(!count || !commands.submit(ops,count,data,89424,context.getCurrentTexture().createView(),640,384))
      throw Error("Rejected frame");
    last=epoch;
    prior=frame;
    slot^=1;
    output.textContent="Device "+epoch+" · Frame "+frame+" · "+commands.live+" resources";
  }
  function advance() {
    frame=(frame+1)%16;
    try {draw(frame===0);} catch(error) {fail(error);}
  }
  async function recreate() {
    pause();
    main.inert=true;
    release();
    const adapter=await navigator.gpu.requestAdapter();
    const next=await adapter.requestDevice();
    if(closed) {next.destroy();return;}
    device=next;
    epoch++;
    device.onuncapturederror=e=>fail(e.error);
    context.configure({device,format});
    commands=commandDevice(device,format,app,app.stride_validate,sources,true);
    const result=await commands.submitChecked(ops,plan(0),data,89424,null);
    if(closed) return;
    if(!result.ok) throw Error(result.message);
    ready=true;
    draw();
    main.inert=false;
  }
  window.addEventListener("pagehide",event=>{pause();if(!event.persisted) close();});
  try {
    await recreate();
    if(location.search==="?measure") {
      main.inert=true;
      const times=[];
      for(const policy of [0,1]) {
        mode.value=policy;
        const batch=[];
        for(frame=0;frame<16;frame++) {
          const t=performance.now();
          draw(frame===0);
          await device.queue.onSubmittedWorkDone();
          if(frame) batch.push(performance.now()-t);
        }
        times.push(batch);
      }
      frame=0;
      draw(true);
      window.timings=times;
      main.inert=false;
    }
    play.onclick=()=>{
      if(timer) return pause();
      play.textContent="Pause";
      timer=setInterval(advance,80);
    };
    document.querySelector("#step").onclick=()=>{pause();advance();};
    document.querySelector("#restart").onclick=mode.onchange=()=>{pause();frame=0;draw(true);};
    document.querySelector("#device").onclick=()=>recreate().catch(fail);
  } catch(error) {fail(error);}
}
start().catch(error=>{output.textContent=error.message;console.error(error);});
