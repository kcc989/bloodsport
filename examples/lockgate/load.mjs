import {createJobs} from "./jobs.mjs";
import {create} from "./engine.mjs";
import {paint} from "./paint.mjs";
import {openStream} from "./output.mjs";

function check(value){if(!value)throw Error("Load invariant failed")}
async function inputs(){
  const read=async file=>new Float32Array(await (await fetch(file)).arrayBuffer());
  const [pcm,trace]=await Promise.all([read("load.pcm"),read("native.bin")]);
  check(pcm.length===288000 && trace.length>0);
  return {pcm,trace};
}

// Reserve one page runtime and both scratch buffers across repeated streams.
// This path is exclusively for simulations dispatched to a worker.
export async function createProducer(){
  const source=await inputs();
  const engine=await create();
  let shared={source,engine,scratch:engine.alloc(18),budget:engine.alloc(2),stats:engine.alloc(42)};
  let busy=false,closed=false;
  return {
    async play(batch){
      if(busy || closed || !batch?.isolated || batch.options || batch.stride)
        throw Error("Invalid isolated playback");
      if(batch.stallMs!==undefined && (!Number.isInteger(batch.stallMs)||batch.stallMs<0||batch.stallMs>200))
        throw RangeError("Invalid producer stress interval");
      if(batch.floor!==undefined && (!Number.isInteger(batch.floor)||batch.floor<2||batch.floor>8))
        throw RangeError("Invalid queue floor");
      if(batch.catchUp!==undefined && (!Number.isInteger(batch.catchUp)||batch.catchUp<0||batch.catchUp>8))
        throw RangeError("Invalid catch-up allowance");
      busy=true;
      try{return await play(false,batch,shared)}
      finally{busy=false}
    },
    memoryBytes(){
      if(closed)throw Error("Closed");
      return shared.engine.memoryBytes();
    },
    close(){
      if(busy)throw Error("Busy");
      if(!closed)shared.engine.close();
      shared=null;
      closed=true;
    }
  };
}
export function trial(guarded,batch=null){return play(guarded,batch,null)}

async function play(guarded,batch,shared){
  // Only the simulation is suspended. Service the audio port between
  // completed steps, without re-entering the suspended WASM instance.
  let observe,submit,interrupted=false,checks=0,last=0,longest=0;
  let probe=false;
  const options=batch?.options;
  const witnessed=[];
  let clockCalls=0;
  const callbacks=batch && !batch.isolated?{
    lockgate_elapsed:()=>{
      ++clockCalls;
      return Math.min(0xffffffff,Math.ceil((performance.now()-last)*1000));
    },
    lockgate_checkpoint:new WebAssembly.Suspending(async(tick,ptr,n)=>{
      longest=Math.max(longest,performance.now()-last);
      if(globalThis.scheduler?.yield)await scheduler.yield();
      else await new Promise(resolve=>setTimeout(resolve,0));
      ++checks;
      if(n!==3 || !result().every(value=>value===-1))return 0;
      if(options){
        const steps=tick-(witnessed.at(-1)??0);
        if(steps<options[0] || steps>options[1] || !traceView().every(t=>t===0xffffffff))return 0;
        witnessed.push(tick);
      }else if(tick!==checks*batch.stride)return 0;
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
      return 1+(probe?3840:stream.stats().pending);
    }
  }:{};
  const engine=shared?.engine??await create(callbacks);
  const {api,key,alloc}=engine;
  const size=batch?.topology?42:18;
  const budget=shared?.budget??alloc(2),stats=shared?.stats??alloc(size);
  const state=()=>new Uint32Array(api.memory.buffer,budget,2);
  const floor=shared?(batch.floor??4):4;
  state().set([floor*960,0]);
  const result=()=>new Float32Array(api.memory.buffer,stats,size);
  const config=options?alloc(options.length):0, output=options?alloc(1000):0;
  const traceView=()=>new Uint32Array(api.memory.buffer,output,1000);
  if(options){
    new Uint32Array(api.memory.buffer,config,options.length).set(options);
    traceView().fill(0xffffffff);
  }
  const run=()=>options
    ?WebAssembly.promising(api.lockgate_timed)(key,batch.count,budget,2,config,options.length,output,1000,stats,18)
    :WebAssembly.promising(api.lockgate_batch)(key,batch.count,batch.stride,budget,2,stats,18);
  const context=new AudioContext({sampleRate:48000,sinkId:{type:"none"}});
  let stream,sink,timeout,worker,pendingJob,profile;
  const jobsHost=batch?.isolated?(batch.session??createJobs()):null;
  try {
    const prepareStart=performance.now();
    if(batch?.isolated)worker=await jobsHost.prepare(batch);
    const setupMs=performance.now()-prepareStart;
    await context.resume();
    const {pcm,trace}=shared?.source??await inputs();
    await context.audioWorklet.addModule("./load-monitor.mjs");
    sink=new AudioWorkletNode(context,"lockgate-monitor",{
      channelCount:2,channelCountMode:"explicit",processorOptions:{pcm}
    });
    const done=new Promise((resolve,reject)=>{
      sink.port.onmessage=({data})=>data.error?reject(Error(data.error)):resolve(data);
      timeout=setTimeout(()=>reject(Error("Monitor timeout")),15000);
    });
    sink.connect(context.destination);
    stream=await openStream(context,7680,sink,batch?.trace?150:0);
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
        check(!await run());
        check(interrupted && checks===2 && result().every(x=>x===-1) &&
          state()[0]===3840 && state()[1]===0);
        probe=interrupted=false;
        if(options)check(traceView().every(t=>t===0xffffffff));
        witnessed.length=0;
        longest=checks=clockCalls=0;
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
        if(++i===floor && !stream.start(context.currentTime+.02))return false;
      }
      return true;
    };
    const stalls=[];
    let catchUpBlocks=0;
    const started=performance.now();
    while(i<150){
      check(await stream.waitForRoom(state()[0],960,3000));
      const [pending,consumed,missing]=observe();
      const room=api.lockgate_queue(floor,8,pending,consumed,missing,budget,2);
      check(room>=0);
      if(!room)continue;
      const busy=batch?i===16:i===16+jobs.length*30;
      const stall=shared && batch.stallMs && i>0 && i<=120 && i%24===0;
      const extra=(busy && guarded || stall && batch.advance)?api.lockgate_cover(pending+960):0;
      check(extra>=0);
      let blocks=1+extra;
      if(shared && batch.catchUp && !extra){
        // Keep dispatch and the deliberate burst boundaries reproducible.
        const limit=i<16?16:(batch.stallMs && i<120?24*(1+Math.floor(i/24)):150);
        const advised=stream.refill(state()[0],960,batch.catchUp*960);
        check(Number.isInteger(advised));
        blocks=Math.max(1,Math.min(advised,limit-i));
        catchUpBlocks+=Math.max(0,blocks-room);
      }
      check(submit(blocks));
      if(stall){
        // Exercise the producer with real main-thread solver and render
        // work. The isolated job owns a different mesh and result buffer.
        const start=performance.now(),clock=context.currentTime;
        const queued=stream.stats().pending;
        let steps=0;
        do{
          check(api.lockgate_junction(key,8,8,4,.45,shared.scratch,18));
          paint(trace,i,2+i*.02,1);
          ++steps;
        }while(performance.now()-start<batch.stallMs);
        stalls.push({block:i,queued,steps,ms:performance.now()-start,
          rendered:Math.round((context.currentTime-clock)*48000)});
      }
      if(busy && worker){
        pendingJob=worker.start();
        paint(trace,17,2.34,1);
      }else if(busy && batch){
        const start=performance.now();
        last=start;
        const ok=await run();
        if(interrupted){
          check(!ok && result().every(x=>x===-1) && await stream.reset());
          if(options)check(traceView().every(t=>t===0xffffffff));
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
    if(worker){
      const job=await pendingJob;
      check(result().every(x=>x===-1));
      if(job.error)throw Error(job.error);
      if(job.cancelled)return {cancelled:true};
      result().set(job.summary);
      jobs.push(job.ms);
      profile={id:job.id,cold:job.cold,bytes:job.bytes,setupMs};
      longest=null;
    }
    check(await stream.sync());
    const s=stream.stats(), h=stream.health();
    check(jobs.length===(batch?1:5) && observed.frames===144000 && s.consumed===observed.frames &&
      s.underruns===observed.silence && h.firstGapAt===observed.first && h.lastGapAt===observed.last &&
      !s.pending && h.gaps===h.resumed && peak<=7680);
    const detail=batch?{checks,longest,summary:[...result()],totalMs:performance.now()-started}:{};
    if(worker)Object.assign(detail,profile);
    if(batch?.trace){
      const snapshot=await stream.timeline();
      check(snapshot && !snapshot.omitted && snapshot.blocks.length===150);
      let due=observed.began;
      for(const [j,b] of snapshot.blocks.entries()){
        check(b.sourceFrame===j*960 && b.frames===960 && b.firstFrame>=b.arrivalFrame);
        check(b.firstFrame-due===observed.gapFrames[j]);
        due=b.firstFrame+b.frames;
      }
      detail.timeline=snapshot.blocks;
      detail.catchUpBlocks=catchUpBlocks;
    }
    if(stalls.length){
      check(stalls.length===5 && observed.gapFrames.reduce((a,b)=>a+b,0)===s.underruns);
      for(const stall of stalls)stall.silence=observed.gapFrames[stall.block];
      detail.stalls=stalls;
    }
    if(options){
      const ticks=traceView();
      check(ticks[0]===result()[2] && witnessed.length===checks &&
        witnessed.every((v,j)=>v===ticks[j+1]) && ticks.subarray(checks+1).every(t=>t===0));
      check(options.length>5?clockCalls===0:clockCalls>0);
      detail.schedule=[...ticks.subarray(0,checks+1)];
    }
    return {...detail,jobs,runs:batch?1:runs,meanMs:sum/7200,peak,...s,...h};
  }finally{
    worker?.abort();
    if(!batch?.session)jobsHost?.close();
    clearTimeout(timeout);
    stream?.close();
    sink?.port.close();
    sink?.disconnect();
    await context.close();
    if(!shared)engine.close();
  }
}
