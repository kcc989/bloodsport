import {openWorkerStream} from "./output.mjs";
import {createJobs} from "./jobs.mjs";

function check(ok){if(!ok)throw Error("Clock alignment failed")}
export async function trial({depth,hold}){
  const context=new AudioContext({sampleRate:48000,sinkId:{type:"none"}});
  const jobs=createJobs();
  let meter,producer,owner,timer;
  try{
    const job=await jobs.prepare({count:200,spike:16384});
    await context.resume();
    await context.audioWorklet.addModule("./clock-meter.mjs");
    meter=new AudioWorkletNode(context,"clock-meter",{channelCount:2,channelCountMode:"explicit"});
    meter.connect(context.destination);
    owner=await openWorkerStream(context,depth,meter,6);
    producer=new Worker("./clock-worker.mjs",{type:"module"});
    let start,reservation;
    const tickets=[];
    const recording=new Promise((resolve,reject)=>{
      meter.port.onmessage=({data})=>data.error?reject(Error(data.error)):resolve(data.capture);
    });
    const report=new Promise((resolve,reject)=>{
      producer.onerror=e=>reject(Error(e.message));
      producer.onmessage=({data})=>{
        if(data.error)return reject(Error(data.error));
        if(data.stats)return resolve(data.stats);
        if(!data.ready)return reject(Error("Invalid worker reply"));
        start=Math.round(context.currentTime*48000)+9600+33;
        meter.port.postMessage({begin:start-256,frames:depth*2+48000});
        const samples=Float32Array.of(1,.625,.125,.125,-.125,-.125);
        const cue=(clock,frame)=>tickets.push(owner.transient({
          id:tickets.length,generation:1,clock,frame,late:"drop",samples
        }));
        cue("context",start-129);
        cue("context",start+depth+137);
        cue("source",depth+137);
        cue("context",start+depth*2+38400);
        producer.postMessage({start,hold});
        reservation=job.start();
      };
      const {endpoint}=owner;
      producer.postMessage(endpoint,[endpoint.port,endpoint.control]);
    });
    const timeout=new Promise((_,reject)=>{
      timer=setTimeout(()=>reject(Error("Clock timeout")),15000);
    });
    const [stats,capture]=await Promise.race([Promise.all([report,recording]),timeout]);
    const cues=await Promise.race([Promise.all(tickets),timeout]);
    const outcome=await reservation;
    check(outcome.summary && stats.underruns>140 && stats.underruns<38400);
    const onsets=[];
    for(let i=0;i<capture.length;i+=2){
      if(Math.max(Math.abs(capture[i]),Math.abs(capture[i+1]))>.4)onsets.push(i/2-256);
    }
    return {start,stats,cues,onsets,summary:[...outcome.summary],
      pcm:new Uint8Array(capture.buffer).toBase64()};
  }finally{
    clearTimeout(timer);
    owner?.close();
    producer?.terminate();
    jobs.close();
    meter?.port.close();
    meter?.disconnect();
    await context.close();
  }
}
