import {commandDevice} from "./commands.js";
const $=id=>document.getElementById(id);
async function read(path) {
  const r=await fetch(path);
  if(!r.ok) throw Error(path+" "+r.status);
  return new Uint8Array(await r.arrayBuffer());
}
async function start() {
  const load=async (path,imports={})=>{
    const {instance}=await WebAssembly.instantiate(await read(path),imports);
    instance.exports.__wasm_call_ctors?.();
    return instance.exports;
  };
  const app=await load("app.wasm",{env:await load("solver.wasm")});
  const [glb,atlas,...code]=await Promise.all(["knight.glb","knight.rgba","scene.wgsl",
    "outline.wgsl","shadow.wgsl","display.wgsl"].map(read));
  const [scene,outline,shadow,display]=code.map(b=>new TextDecoder().decode(b));
  const adapter=await navigator.gpu.requestAdapter();
  if(!adapter) throw Error("WebGPU unavailable");
  const device=await adapter.requestDevice();
  const canvas=document.querySelector("canvas"),context=canvas.getContext("webgpu");
  const format=navigator.gpu.getPreferredCanvasFormat();
  const heap=[];
  function alloc(n){
    const p=app.blood_alloc(n,16)>>>0;
    if(!p) throw Error("Allocation failed");
    heap.push([p,n]);
    return p;
  }
  const bytes=(p,n)=>new Uint8Array(app.memory.buffer,p,n);
  const floats=(p,n)=>new Float32Array(app.memory.buffer,p,n);
  let renderer,ops,ready=false,closed=false,raf=0,audio,source,generation=0;
  function pause(){
    ++generation;
    if(source){source.stop();source.disconnect();source=null;}
    cancelAnimationFrame(raf);
    raf=0;
    $("play").textContent="Play";
  }
  function close(){
    if(closed) return;
    closed=true;
    pause();
    audio?.close();
    const released=!ready || (renderer.submit(ops,app.studio_close(ops,14),0,0,null) && !renderer.live);
    renderer?.close();
    for(const [p,n] of heap.reverse()) app.blood_free(p,n);
    heap.length=0;
    context.unconfigure();
    device.destroy();
    if(!released) throw Error("Resource disposal failed");
  }
  addEventListener("pagehide",e=>{if(!e.persisted) close()});
  try {
    context.configure({device,format});
    renderer=commandDevice(device,format,app,app.studio_validate,[scene,outline,shadow+display],true);
    ops=alloc(448);
    const model=alloc(2903664),frame=alloc(80),keys=alloc(120),rows=alloc(5760),pcm=alloc(38400);
    const mesh=alloc(glb.length),paint=alloc(atlas.length);
    bytes(mesh,glb.length).set(glb);
    bytes(paint,atlas.length).set(atlas);
    const t0=performance.now();
    if(!app.studio_model(mesh,glb.length,paint,atlas.length,model,725916)) throw Error("Invalid model");
    const importMs=performance.now()-t0;
    const result=await renderer.submitChecked(ops,app.studio_open(ops,14),model,2903664,null);
    if(!result.ok) throw Error(result.message+JSON.stringify(result.diagnostics));
    ready=true;
    let landing,simulationMs;
    function simulate(){
      const tape=bytes(keys,120).fill(0);
      if(+$("jump").value<120) tape[+$("jump").value]=1;
      const start=performance.now();
      landing=app.studio_motion(keys,120,rows,1440,pcm,9600)-1;
      simulationMs=performance.now()-start;
      if(landing<0) throw Error("Motion failed");
      $("event").value=landing?"Landing · tick "+landing:"No impact";
    }
    function draw(tick){
      const ink=+$("ink").value,ev=+$("exposure").value;
      const n=app.studio_draw(ops,14,frame,20,rows,1440,tick,ink,ev);
      if(!n || !renderer.submit(ops,n,frame,80,context.getCurrentTexture().createView(),768,512))
        throw Error("Frame rejected");
      const row=floats(rows+48*tick,12);
      $("tick").value=tick;
      $("time").value=String(tick).padStart(3,"0")+" / 119";
      $("ev").value=ev+"%";
      $("width").value=ink?ink+" px":"Off";
      $("state").value=(row[3]?"GROUNDED":"AIRBORNE")+" · "+(row[4]<0?"AMBER":"CYAN");
    }
    async function play(at){
      pause();
      const token=generation;
      if($("sound").checked){
        audio??=new AudioContext();
        await audio.resume();
        if(token!==generation) return;
      }
      const clock=()=>audio?.state==="running"?audio.currentTime:performance.now()/1000;
      const origin=clock();
      if($("sound").checked && landing && landing>=at){
        const buffer=audio.createBuffer(2,4800,48000);
        const data=floats(pcm,9600);
        for(let c=0;c<2;c++) buffer.copyToChannel(data.filter((_,i)=>i%2===c),c);
        source=audio.createBufferSource();
        source.buffer=buffer;
        source.connect(audio.destination);
        source.start(origin+(landing-at)/60);
      }
      $("play").textContent="Pause";
      function advance(){
        const tick=Math.min(119,at+Math.floor((clock()-origin)*60));
        draw(tick);
        if(tick<119) raf=requestAnimationFrame(advance);
        else pause();
      }
      advance();
    }
    const refresh=()=>{pause();draw(+$("tick").value)};
    $("play").onclick=()=>raf?pause():play(+$("tick").value===119?0:+$("tick").value);
    $("replay").onclick=()=>play(0);
    $("ink").oninput=$("exposure").oninput=$("tick").oninput=refresh;
    $("sound").onchange=pause;
    $("jump").onchange=()=>{pause();simulate();draw(+$("tick").value)};
    $("reset").onclick=()=>{
      pause();
      $("exposure").value=100;
      $("ink").value=2;
      $("jump").value=12;
      $("sound").checked=true;
      simulate();
      draw(28);
    };
    simulate();
    draw(28);
    window.studio={close,draw,wait:()=>device.queue.onSubmittedWorkDone(),
      live:()=>[renderer.live,heap.length,audio?.state],
      report:()=>({importMs,simulationMs,landing,rows:Array.from(floats(rows,1440)),pcm:Array.from(floats(pcm,9600))})};
  } catch(err){close();throw err;}
}
start().catch(err=>{$("state").value=err.message;console.error(err)});
