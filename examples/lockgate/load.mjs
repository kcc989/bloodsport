import {create} from "./engine.mjs";
import {paint} from "./paint.mjs";
import {openStream} from "./output.mjs";

function check(value){if(!value)throw Error("Load invariant failed")}
export async function trial(guarded){
  const engine=await create();
  const {api,key,alloc}=engine;
  const budget=alloc(2),stats=alloc(18);
  const state=()=>new Uint32Array(api.memory.buffer,budget,2);
  state().set([3840,0]);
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
    while(i<150){
      check(await stream.waitForRoom(state()[0],960,3000));
      const s=stream.stats();
      const room=api.lockgate_queue(4,8,s.pending,s.consumed-played,s.underruns-missed,budget,2);
      played=s.consumed;
      missed=s.underruns;
      check(room>=0);
      if(!room)continue;
      const busy=i===16+jobs.length*30;
      const extra=busy && guarded?api.lockgate_cover(s.pending+960):0;
      check(extra>=0);
      for(let n=0;n<=extra;n++){
        check(stream.push(block(i),i===149));
        const pending=stream.stats().pending;
        peak=Math.max(peak,pending);
        sum+=pending;
        if(++i===4)check(stream.start(context.currentTime+.02));
      }
      if(busy){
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
    check(jobs.length===5 && observed.frames===144000 && s.consumed===observed.frames &&
      s.underruns===observed.silence && h.firstGapAt===observed.first && h.lastGapAt===observed.last &&
      !s.pending && h.gaps===h.resumed && peak<=7680);
    return {jobs,runs,meanMs:sum/7200,peak,...s,...h};
  }finally{
    clearTimeout(timeout);
    stream?.close();
    sink?.disconnect();
    await context.close();
    engine.close();
  }
}
