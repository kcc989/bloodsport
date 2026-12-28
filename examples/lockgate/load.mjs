import {create} from "./engine.mjs";
import {paint} from "./paint.mjs";
import {openStream} from "./output.mjs";

function check(value){if(!value)throw Error("Load invariant failed")}
export async function trial(guarded,batch=null){
  // Only the simulation is suspended. Service the audio port between
  // completed steps, without re-entering the suspended WASM instance.
  let observe,submit,interrupted=false,checks=0,last=0,longest=0;
  let probe=false;
  const callbacks=batch?{
    lockgate_checkpoint:new WebAssembly.Suspending(async(tick,ptr,n)=>{
      longest=Math.max(longest,performance.now()-last);
      if(globalThis.scheduler?.yield)await scheduler.yield();
      else await new Promise(resolve=>setTimeout(resolve,0));
      if(n!==3 || tick!==++checks*batch.stride ||
         !result().every(value=>value===-1))return 0;
      if(!probe)batch.onCheckpoint?.(tick);
      if(probe?checks===2:batch.signal?.aborted){
        interrupted=true;
        return 0;
      }
      // Acknowledge any outstanding consumption before choosing a refill.
      if(!probe && !await stream.sync())return 0;
      if(!probe && batch.signal?.aborted){interrupted=true;return 0}
      new Uint32Array(api.memory.buffer,ptr>>>0,n).set(probe?[3840,0,0]:observe());
      return 1;
    }),
    lockgate_topup:n=>{
      if(!probe && !submit(n))return 0;
      last=performance.now();
      return 1;
    }
  }:{};
  const engine=await create(callbacks);
  const {api,key,alloc}=engine;
  const budget=alloc(2),stats=alloc(18);
  const state=()=>new Uint32Array(api.memory.buffer,budget,2);
  state().set([3840,0]);
  const result=()=>new Float32Array(api.memory.buffer,stats,18);
  const run=batch?WebAssembly.promising(api.lockgate_batch):null;
  const context=new AudioContext({sampleRate:48000,sinkId:{type:"none"}});
  let stream,sink,timeout;
  try {
    await context.resume();
    const pcm=new Float32Array(await (await fetch("load.pcm")).arrayBuffer());
    const trace=new Float32Array(await (await fetch("native.bin")).arrayBuffer());
    await context.audioWorklet.addModule("./load-monitor.mjs");
    sink=new AudioWorkletNode(context,"lockgate-monitor",{
      channelCount:2,channelCountMode:"explicit",processorOptions:{pcm}
    });
    const done=new Promise((resolve,reject)=>{
      sink.port.onmessage=({data})=>data.error?reject(Error(data.error)):resolve(data);
      timeout=setTimeout(()=>reject(Error("Monitor timeout")),15000);
    });
    sink.connect(context.destination);
    stream=await openStream(context,7680,sink);
    const block=i=>pcm.subarray(i*1920,(i+1)*1920);
    check(stream.push(block(1)) && await stream.reset() && stream.stats().discarded===960);
    check(stream.health().lastDiscardAt===0 && stream.health().lastDiscardFrames===960);
    let played=0,missed=0,i=0,runs=0,peak=0,sum=0;
    const jobs=[];
    if(batch){
      result().fill(-1);
      if(batch.stride){
        // Exercise cancellation after at least one successful suspension.
        probe=true;
        check(!await run(key,batch.count,batch.stride,budget,2,stats,18));
        check(interrupted && checks===2 && result().every(x=>x===-1) &&
          state()[0]===3840 && state()[1]===0);
        probe=interrupted=false;
        longest=checks=0;
      }
    }
    observe=()=>{
      const s=stream.stats();
      const delta=[s.pending,s.consumed-played,s.underruns-missed];
      played=s.consumed;
      missed=s.underruns;
      return delta;
    };
    submit=n=>{
      for(let j=0;j<n && i<150;j++){
        if(!stream.push(block(i),i===149))return false;
        const pending=stream.stats().pending;
        peak=Math.max(peak,pending);
        sum+=pending;
        if(++i===4 && !stream.start(context.currentTime+.02))return false;
      }
      return true;
    };
    const started=performance.now();
    while(i<150){
      check(await stream.waitForRoom(state()[0],960,3000));
      const [pending,consumed,missing]=observe();
      const room=api.lockgate_queue(4,8,pending,consumed,missing,budget,2);
      check(room>=0);
      if(!room)continue;
      const busy=batch?i===16:i===16+jobs.length*30;
      const extra=busy && guarded?api.lockgate_cover(pending+960):0;
      check(extra>=0 && submit(1+extra));
      if(busy && batch){
        const start=performance.now();
        last=start;
        const ok=await run(key,batch.count,batch.stride,budget,2,stats,18);
        if(interrupted){
          check(!ok && result().every(x=>x===-1) && await stream.reset());
          const stopped=stream.stats();
          check(!stopped.pending && stopped.consumed+stopped.discarded===(i+1)*960);
          return {cancelled:true,checks,...stopped};
        }
        check(ok && result()[0]===batch.count);
        longest=Math.max(longest,performance.now()-last);
        jobs.push(performance.now()-start);
        paint(trace,17,2.34,1);
      }else if(busy){
        const start=performance.now();
        do {
          check(api.lockgate_junction(key,8,8,4,.45,stats,18));
          check(new Float32Array(api.memory.buffer,stats,18)[0]===8);
          paint(trace,i,2+i*.02,1);
          runs++;
        }while(performance.now()-start<95);
        jobs.push(performance.now()-start);
      }
    }
    const observed=await done;
    check(await stream.sync());
    const s=stream.stats(), h=stream.health();
    check(jobs.length===(batch?1:5) && observed.frames===144000 && s.consumed===observed.frames &&
      s.underruns===observed.silence && h.firstGapAt===observed.first && h.lastGapAt===observed.last &&
      !s.pending && h.gaps===h.resumed && peak<=7680);
    const detail=batch?{checks,longest,summary:[...result()],totalMs:performance.now()-started}:{};
    return {...detail,jobs,runs:batch?1:runs,meanMs:sum/7200,peak,...s,...h};
  }finally{
    clearTimeout(timeout);
    stream?.close();
    sink?.disconnect();
    await context.close();
    engine.close();
  }
}
