import {commandDevice} from "./commands.js";
const el=q=>document.querySelector(q);
const canvas=el("canvas"),main=el("main"),output=el("output"),time=el("#time");
const play=el("#play"),pick=el("#pick"),light=el("#light"),gain=el("#gain"),mode=el("#mode");
async function run() {
  const query=new URLSearchParams(location.search);
  const measure=query.has("measure"),full=!measure && query.has("full");
  const adapter=await navigator.gpu?.requestAdapter();
  if(!adapter) throw Error("WebGPU adapter unavailable. Use a WebGPU browser or the native host.");
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [scene,selection,step,project,order,soft,base,extract,reduce,expand,grade,transfer,meter]=
    await Promise.all(["helios","selection","particle_step","particle_project","particle_order",
      "particle_soft","bloom","bloom_extract","bloom_reduce","bloom_expand","bloom_grade","shadow",...(measure?["meter"]:[])]
      .map(async name=>{
        const response=await fetch(name+".wgsl");
        if(!response.ok) throw Error("Missing "+name+".wgsl");
        return response.text();
      }));
  const sources=[scene,selection,step,project,order,soft,base+extract,base+reduce,base+expand,transfer+base+grade];
  if(measure) sources.push(meter);
  const device=await adapter.requestDevice();
  const l=device.limits;
  if(l.maxColorAttachments<2 || l.maxColorAttachmentBytesPerSample<16 ||
     l.maxStorageBufferBindingSize<(measure?3932160:32000) || l.maxComputeWorkgroupStorageSize<4160) {
    device.destroy();
    throw Error("Helios needs two color targets, 16 attachment bytes per sample and particle storage.");
  }
  const format=navigator.gpu.getPreferredCanvasFormat(),context=canvas.getContext("webgpu");
  context.configure({device,format});
  const ops=app.blood_alloc(2560,16)>>>0,data=app.blood_alloc(33024,16)>>>0;
  const commands=commandDevice(device,format,app,app.tile_validate,sources,true);
  let ready=false,closed=false,ids,pending,timer=0;
  const plan=(phase,reset=0,steps=0)=>app.helios_plan(ops,80,data,8256,phase,reset,steps,
    +pick.value,+light.value,+gain.value,+mode.value);
  function pause() {
    clearTimeout(timer);
    timer=0;
    play.textContent="Play";
  }
  function close(lost=false) {
    if(closed) return;
    closed=true;
    main.inert=true;
    pause();
    const ok=lost || !ready || (commands.submit(ops,plan(3,+measure),data,0,null) && commands.live===0);
    commands.close();
    if(ops) app.blood_free(ops,2560);
    if(data) app.blood_free(data,33024);
    context.unconfigure();
    if(!lost) device.destroy();
    if(!ok) throw Error("Release failed");
  }
  function fail(error) {
    close();
    output.textContent=error.message;
    console.error(error);
  }
  function draw(reset=0,steps=0,phase=4) {
    if(closed) return;
    if(!commands.submit(ops,plan(full?1:phase,reset,steps),data,reset?33024:256,context.getCurrentTexture().createView(),640,384))
      throw Error("Frame rejected");
    output.textContent=(+time.value/8).toFixed(3)+" s · "+commands.live+" resources";
  }
  function advance() {
    time.value=(+time.value+1)%25;
    const reset=+(+time.value===0);
    draw(reset,1-reset);
  }
  async function tick() {
    const handle=timer,start=performance.now();
    advance();
    await device.queue.onSubmittedWorkDone();
    if(timer===handle && !closed) timer=setTimeout(()=>tick().catch(fail),Math.max(0,125-performance.now()+start));
  }
  try {
    if(!ops || !data) throw Error("Missing packet storage");
    device.onuncapturederror=e=>fail(e.error);
    device.lost.then(()=>{
      if(closed) return;
      close(true);
      output.textContent="GPU device lost. Reload to rebuild the scene.";
    });
    const checked=await commands.submitChecked(ops,plan(0,+measure),data,0,null);
    if(closed) return;
    if(!checked.ok) throw Error(checked.message+JSON.stringify(checked.diagnostics));
    ready=true;
    window.addEventListener("pagehide",e=>{
      pause();
      if(!e.persisted) {
        if(pending) pending.then(()=>close(),()=>close());
        else close();
      }
    });
    if(measure) {
      const samples={1:[],4:[],5:[]};
      for(let i=0;i<13;i++) {
        for(const phase of (i%2?[4,1]:[1,4])) {
          gain.value=65;
          draw(1,i+2,1);
          await device.queue.onSubmittedWorkDone();
          const start=performance.now();
          draw(0,1,phase);
          await device.queue.onSubmittedWorkDone();
          if(i) samples[phase].push(performance.now()-start);
        }
        gain.value=i*10;
        const start=performance.now();
        draw(0,0,5);
        await device.queue.onSubmittedWorkDone();
        if(i) samples[5].push(performance.now()-start);
      }
      gain.value=65;
      window.timings=samples;
      const info=adapter.info;
      const wallMs={};
      for(const [phase,label] of [[1,"full"],[4,"retained"],[5,"grade"]]) {
        const v=[...samples[phase]].sort((a,b)=>a-b);
        wallMs[label]={p50:(v[5]+v[6])/2,p95:v[10]+.45*(v[11]-v[10])};
      }
      window.profile={vendor:info?.vendor,architecture:info?.architecture,
        description:info?.description,fallback:info?.isFallbackAdapter,wallMs};
      console.info("Helios",JSON.stringify(window.profile));
      window.inspectFrame=async()=>{
        if(!commands.submit(ops,plan(2),data,0,null)) throw Error("Meter rejected");
        const pair=await commands.readBuffer(46,0,3932160,3932160);
        return Array.from(new Uint16Array(pair.buffer).filter((_,i)=>i%4096<8));
      };
    }
    play.onclick=()=>{
      if(timer) return pause();
      play.textContent="Pause";
      timer=setTimeout(()=>tick().catch(fail),0);
    };
    el("#step").onclick=()=>{pause();advance();};
    el("#reset").onclick=()=>{
      pause();
      time.value=8;pick.value=2;light.value=100;gain.value=65;mode.value=2;
      draw(1,8,1);
    };
    mode.onchange=pick.onchange=()=>{pause();draw();};
    light.oninput=()=>{pause();draw(0,0,1);};
    gain.oninput=()=>{pause();draw(0,0,5);};
    time.oninput=()=>{pause();draw(1,+time.value);};
    canvas.onclick=async e=>{
      pause();
      const x=Math.floor(e.offsetX*640/canvas.clientWidth),y=Math.floor(e.offsetY*384/canvas.clientHeight);
      if(x<0 || y<0 || x>=640 || y>=384 || pending) return;
      main.inert=true;
      try {
        // Opaque geometry is fixed. Reuse one ID readback across all light and particle changes.
        if(!ids) {
          pending=commands.read(3,983040);
          ids=(await pending).rgba;
        }
        pick.value=ids[(640*y+x)*4];
        draw();
      } catch(error) {fail(error);}
      finally {pending=null;main.inert=closed;}
    };
    draw(1,8,1);
    main.inert=closed;
  } catch(error) {fail(error);}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
