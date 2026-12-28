import {openWorkerStream} from "./output.mjs";
import {create} from "./engine.mjs";
import {createJobs} from "./jobs.mjs";
import {paint} from "./paint.mjs";

function check(ok){if(!ok)throw Error("Control trial invariant failed")}
export async function trial({depth,stall,late,route="original"}){
  const context=new AudioContext({sampleRate:48000,sinkId:{type:"none"}});
  const jobs=createJobs();
  const cues=[];
  const commands=[],receipts=[],outstanding=new Set();
  let worker,stream,sink,engine,deadline,wake,clock=0,job,run;
  let peak=0;
  function send(command){
    if(outstanding.size===4)return false;
    const id=commands.length;
    if(command.tick && route!=="original"){
      const ticket=stream.transient({id,generation:command.generation,frame:command.target,
        late,samples:Float32Array.of(1,.625,.125,.125,-.125,-.125)});
      // Fall back only on synchronous refusal. An accepted cue is never
      // submitted a second time, even if the lane drops it as late.
      if(ticket==="disabled" || ticket==="full")command.bus="buffered";
      else{
        check(ticket instanceof Promise);
        cues.push(ticket);
        command.bus="direct";
      }
    }
    commands.push({...command,id});
    outstanding.add(id);
    peak=Math.max(peak,outstanding.size);
    worker.postMessage(commands[id]);
    return true;
  }
  // Wait for acknowledged source time. Simulate ten steps, then publish
  // the final measured transform with the caller's original target.
  async function prepare(tick){
    if(tick===120)return 0;
    if(tick%10===0 && clock<tick+10)await new Promise(resolve=>{wake=resolve});
    return clock>=tick+1?1:0;
  }
  function submit(tick){
    if((tick+1)%10)return 1;
    const number=(tick+1)/10;
    const trace=new Float32Array(engine.api.memory.buffer,engine.data,20000);
    const start=performance.now();
    const hold=number%3===0?stall:0;
    do{paint(trace,tick,4,1)}while(performance.now()-start<hold);
    const index=tick*20+5*(number%4);
    const lead=number%2?3:6;
    return +send({generation:2,tick:tick+1,target:(tick+1+lead)*960+137,
      x:trace[index],z:trace[index+2],level:number%2?1:.5,late,hold});
  }
  try{
    await context.resume();
    engine=await create({lockgate_prepare:new WebAssembly.Suspending(prepare),lockgate_submit:submit});
    const reserved=await jobs.prepare({count:200,spike:16384});
    await context.audioWorklet.addModule("./control-meter.mjs");
    sink=new AudioWorkletNode(context,"control-meter",{
      channelCount:2,channelCountMode:"explicit",processorOptions:{frames:144000}
    });
    sink.connect(context.destination);
    stream=await openWorkerStream(context,depth,sink,route==="direct"?4:0);
    const meter=new Promise(resolve=>{sink.port.onmessage=e=>resolve(e.data)});
    worker=new Worker("./control-worker.mjs",{type:"module"});
    const done=new Promise((resolve,reject)=>{
      worker.onerror=e=>reject(Error(e.message));
      worker.onmessage=({data})=>{
        try{
          if(data.error)throw Error(data.error);
          if(data.ready){
            for(let i=0;i<4;i++)check(send({generation:1,target:100+i,late,x:2,z:3,level:1}));
            check(!send({generation:1,target:105,late}));
            worker.postMessage({reset:true});
          }else if(data.receipt){
            check(outstanding.delete(data.receipt.id));
            receipts.push(data.receipt);
          }else if(data.generation){
            check(data.generation===2 && !outstanding.size);
            check(send({generation:1,target:12000,late}));
            job=reserved.start();
            run=WebAssembly.promising(engine.api.lockgate_run)(engine.key,2,
              engine.data,20000,engine.stats,10);
            run.catch(reject);
          }else if(data.tick){
            check(data.tick===clock+10);
            clock=data.tick;
            wake?.();
          }else if(data.stats)resolve(data.stats);
        }catch(e){reject(e)}
      };
      const {endpoint}=stream;
      worker.postMessage({endpoint},[endpoint.port,endpoint.control]);
    });
    const timeout=new Promise((_,reject)=>{
      deadline=setTimeout(()=>reject(Error("control timeout")),15000);
    });
    const [stats,{samples,positions}]=await Promise.race([Promise.all([done,meter]),timeout]);
    check(run && !await run && clock===120 && !outstanding.size && receipts.length===17);
    const results=await Promise.race([Promise.all(cues),timeout]);
    const outcome=await job;
    check(outcome.summary);
    const onsets=[];
    for(let i=0;i<positions.length;i++){
      if(Math.max(Math.abs(samples[2*i]),Math.abs(samples[2*i+1]))>.4)
        onsets.push([i,positions[i]-positions[0]]);
    }
    const gaps=[];
    for(let i=1;i<positions.length;i++){
      const gap=positions[i]-positions[i-1]-1;
      if(gap)gaps.push([i,gap]);
    }
    check(stats.underruns===gaps.reduce((sum,[,n])=>sum+n,0));
    return {stats,peak,cues:results,commands,receipts,gaps,onsets,summary:[...outcome.summary],
      pcm:new Uint8Array(samples.buffer).toBase64()};
  }finally{
    clearTimeout(deadline);
    worker?.terminate();
    stream?.close();
    jobs.close();
    wake?.();
    await run?.catch(()=>{});
    engine?.close();
    sink?.port.close();
    sink?.disconnect();
    await context.close();
  }
}
