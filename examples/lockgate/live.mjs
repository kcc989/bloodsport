import {create} from "./engine.mjs";
import {paint} from "./paint.mjs";
import {openStream} from "./output.mjs";

const $=id=>document.getElementById(id);
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const blockFrames=960;
const quantaPerSecond=48000/128;
let stopped=false,early=false;
const profiles={low:[2,false],balanced:[4,true],reliable:[8,false]};
$("profile").onchange=()=>{
  const preset=profiles[$("profile").value];
  if(preset){
    $("depth").value=String(preset[0]);
    $("adaptive").checked=preset[1];
  }
};
$("depth").onchange=$("adaptive").onchange=()=>{$("profile").value="custom"};
for(const id of ["ear","flip","shade"])$(id).oninput=()=>{$("auto").checked=false};
$("stop").onclick=()=>{stopped=true};
$("gate").onclick=()=>{early=true};
export let last;
async function play(){
  const initial=Number($("depth").value);
  const ceiling=$("adaptive").checked?8:initial;
  const capacity=ceiling*blockFrames;
  let target=initial,played=0,missed=0,sum=0,budget;
  $("profile").disabled=$("depth").disabled=$("adaptive").disabled=true;
  stopped=early=false;
  $("start").disabled=true;
  $("stop").disabled=false;
  $("gate").disabled=false;
  $("report").textContent="Loading simulation…";
  let started;
  const costs=new Float32Array(1000);
  let context,stream,engine,peak=0,opens=1000,ticks=0;
  const view=(ptr,n)=>new Float32Array(engine.api.memory.buffer,ptr>>>0,n);
  // Suspend before stepping the solver. No Wasm view survives an await.
  async function prepare(tick,ptr,n){
    if(n!==4)return 0;
    // A lower target can require another drain before committing this tick.
    for(;;){
      if(stopped || !await stream.waitForRoom(target*blockFrames,blockFrames,3000) || stopped)return 0;
      const stats=stream.stats();
      const room=engine.api.lockgate_queue(initial,ceiling,stats.pending,
        stats.consumed-played,stats.underruns-missed,budget,2);
      if(room<0)return 0;
      played=stats.consumed;
      missed=stats.underruns;
      target=new Uint32Array(engine.api.memory.buffer,budget,2)[0]/blockFrames;
      last.target=target;
      last.maxTarget=Math.max(last.maxTarget,target);
      if(room)break;
    }
    const c=view(ptr,n);
    if($("auto").checked){
      $("ear").value=c[0];
      $("flip").checked=c[1]<0;
      $("shade").value=c[2];
    }else{
      c[0]=$("ear").valueAsNumber;
      c[1]=$("flip").checked?-1:1;
      c[2]=$("shade").valueAsNumber;
    }
    if(early)c[3]=1;
    if(c[3]){
      opens=Math.min(opens,tick);
      $("gate").disabled=true;
    }
    last.controls=[...c];
    started=performance.now();
    return 1;
  }
  function submit(tick,ptr,n){
    if(n!==1920 || tick!==ticks)return 0;
    const block=view(ptr,n);
    if(!stream.push(block,tick===999))return 0;
    if(tick+1===initial && !stream.start((Math.ceil(context.currentTime*quantaPerSecond)+4)/quantaPerSecond))return 0;
    sum+=stream.stats().pending;
    peak=Math.max(peak,stream.stats().pending);
    costs[tick]=performance.now()-started;
    if(tick===4)last.warmBytes=engine.api.memory.buffer.byteLength;
    last.ticks=++ticks;
    const trace=view(engine.data,20000);
    paint(trace,tick,last.controls[0],last.controls[1],opens);
    $("report").textContent=ticks+" ticks · "+stream.stats().pending+" frames pending · "+target*20+" ms target";
    // Optional synchronous instrumentation. Copy only if retaining a block.
    if(observer)observer(tick,block,trace.subarray(tick*20,tick*20+20));
    return 1;
  }
  last={ticks:0,maxTarget:initial};
  try{
    context=new AudioContext({sampleRate:48000});
    await context.resume();
    stream=await openStream(context,capacity);
    engine=await create({lockgate_prepare:new WebAssembly.Suspending(prepare),lockgate_submit:submit});
    budget=engine.alloc(2);
    new Uint32Array(engine.api.memory.buffer,budget,2).set([initial*blockFrames,0]);
    const run=WebAssembly.promising(engine.api.lockgate_run);
    const ok=await run(engine.key,initial,engine.data,20000,engine.stats,10);
    if(!ok && !stopped)throw Error("Simulation or stream failed");
    const deadline=performance.now()+3000;
    while(!stopped && stream.stats().pending && performance.now()<deadline)await sleep(3);
    if(stopped){
      // Fence the old producer before closing the node. Count the played
      // prefix and the exact queued tail, even for a split 960-frame block.
      let timer;
      try{
        const timeout=new Promise(resolve=>{timer=setTimeout(()=>resolve(false),3000)});
        if(!await Promise.race([stream.reset(),timeout]))throw Error("Stop acknowledgement failed");
      }finally{clearTimeout(timer)}
    }
    const stats=stream.stats();
    if(stats.consumed+stats.discarded!==ticks*blockFrames)throw Error("Unaccounted PCM frames");
    if(!stopped && (stats.state!=="started" || stats.consumed!==960000))throw Error("Incomplete stream");
    last.meanQueuedMs=ticks?sum/(48*ticks):0;
    const sorted=costs.subarray(0,ticks).sort();
    last.p95ms=sorted[Math.floor(ticks*.95)];
    last.maxms=sorted[ticks-1];
    last.endBytes=engine.api.memory.buffer.byteLength;
    Object.assign(last,{...stats,...stream.health(),peak,opens,metrics:[...view(engine.stats,10)],stopped});
    $("report").textContent=(stopped?"Stopped":"Complete")+" · "+stats.consumed+" frames consumed · "+stats.discarded+" discarded · "+last.meanQueuedMs.toFixed(1)+" ms mean queued · "+peak+" peak queued · "+stats.underruns+" missed frames · "+last.resumed+"/"+last.gaps+" gaps recovered · longest "+last.longestGapMs.toFixed(1)+" ms";
  }catch(error){
    last.error=String(error);
    $("report").textContent=last.error;
  }finally{
    engine?.close();
    stream?.close();
    if(context)await context.close();
    last.closed=true;
    $("profile").disabled=$("depth").disabled=$("adaptive").disabled=false;
    $("start").disabled=false;
    $("stop").disabled=$("gate").disabled=true;
  }
}
let observer;
export function observe(callback){observer=callback}
if(WebAssembly.Suspending && WebAssembly.promising && globalThis.AudioWorkletNode){
  $("start").disabled=false;
  $("start").onclick=play;
}else $("report").textContent="Live mode needs WebAssembly JSPI and AudioWorklet. Use Replay below.";
