import {create} from "./engine.mjs";
import {createJobs} from "./jobs.mjs";
import {paint} from "./paint.mjs";
import {pump} from "./pcm-pump.mjs";
import {openStream,openWorkerStream} from "./output.mjs";

const read=async file=>new Float32Array(await (await fetch(file)).arrayBuffer());
const [source,pcm,trace,engine]=await Promise.all([
  read("scripted.pcm"),read("load.pcm"),read("native.bin"),create()
]);
const scratch=engine.alloc(18);
export function close(){engine.close()}

export async function trial({isolated,stall,depth}){
  const context=new AudioContext({sampleRate:48000,sinkId:{type:"none"}});
  const jobs=createJobs();
  let sink,producer,stream,timer,pending;
  const bursts=[];
  try{
    const job=await jobs.prepare({count:200,spike:16384});
    await context.resume();
    await context.audioWorklet.addModule("./load-monitor.mjs");
    sink=new AudioWorkletNode(context,"lockgate-monitor",{
      channelCount:2,channelCountMode:"explicit",processorOptions:{pcm}
    });
    sink.connect(context.destination);
    const monitor=new Promise((resolve,reject)=>{
      sink.port.onmessage=({data})=>data.error?reject(Error(data.error)):resolve(data);
      timer=setTimeout(()=>reject(Error("Monitor timeout")),15000);
    });
    function progress(index){
      if(index===16){pending=job.start();return}
      if(!stall)return;
      const start=performance.now(),clock=context.currentTime;
      let steps=0;
      do{
        if(!engine.api.lockgate_junction(engine.key,8,8,4,.45,scratch,18))throw Error("Solver failed");
        paint(trace,index,2+index*.02,1);
        ++steps;
      }while(performance.now()-start<stall);
      bursts.push({steps,ms:performance.now()-start,frames:Math.round((context.currentTime-clock)*48000)});
    }
    stream=await (isolated?openWorkerStream:openStream)(context,depth,sink);
    const start=performance.now();
    const run=isolated?new Promise((resolve,reject)=>{
      producer=new Worker("./pcm-worker.mjs",{type:"module"});
      producer.onerror=e=>reject(Error(e.message));
      producer.onmessage=({data})=>{
        if(data.error)reject(Error(data.error));
        else if(data.result)resolve(data.result);
        else try{progress(data.index)}catch(e){reject(e)}
      };
      const {endpoint}=stream;
      const clip=source.slice(0,288000);
      producer.postMessage({endpoint,source:clip},[endpoint.port,endpoint.control,clip.buffer]);
    }):pump(stream,source,depth,progress);
    const [observed,report]=await Promise.all([monitor,run]);
    const outcome=await pending;
    if(!outcome?.summary || !outcome.cold || observed.frames!==144000 ||
       observed.silence!==report.missing || bursts.length!==(stall?5:0))throw Error("Replay mismatch");
    return {...report,bursts,totalMs:performance.now()-start,jobMs:outcome.ms,summary:[...outcome.summary]};
  }finally{
    clearTimeout(timer);
    producer?.terminate();
    stream?.close();
    jobs.close();
    sink?.port.close();
    sink?.disconnect();
    await context.close();
  }
}
