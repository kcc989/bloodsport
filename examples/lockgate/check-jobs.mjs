import {createJobs} from "./jobs.mjs";
const check=value=>{if(!value)throw Error("Unexpected worker state")};

export async function checkJobs(count,spike){
  let worker,mode="cancel",previous;
  const session=createJobs(()=>{
    worker=new Worker("./job.mjs",{type:"module"});
    const send=worker.postMessage.bind(worker);
    worker.postMessage=request=>send({...request,spike:mode==="fail"?0:request.spike});
    worker.addEventListener("error",e=>e.preventDefault());
    return worker;
  });
  const stale=id=>({data:{type:"done",id,ms:1,summary:new Float32Array(18).fill(count),bytes:[1,1,1]}});
  try{
    const controller=new AbortController();
    const job=await session.prepare({count,spike,signal:controller.signal,onStarted(){controller.abort()}});
    previous=worker.onmessage;
    const pending=job.start();
    check(!session.recycle());
    check(await session.prepare({count,spike}).then(()=>false,e=>e.message==="Busy"));
    const stopped=await pending;
    check(stopped.cancelled && !stopped.summary);
    mode="fail";
    const failed=await session.prepare({count,spike});
    previous(stale(job.id));
    job.abort();
    const failure=await failed.start();
    check(failure.error && !failure.summary);
    mode="partial";
    const partial=await session.prepare({count,spike,onStarted(){
      worker.onmessage({data:{...stale(partial.id).data,summary:new Float32Array(17)}});
    }});
    const invalid=await partial.start();
    check(invalid.error==="Invalid worker reply" && !invalid.summary);
    mode="ok";
    const next=await session.prepare({count,spike,onStarted(){
      worker.onmessage(stale(partial.id));
    }});
    const complete=await next.start();
    check(complete.summary && complete.id===4 && complete.summary[9]>count);
    // Same worker, same input, previous valid ID. A count-only check would
    // accept the synthetic stale reply and corrupt this result.
    const warm=await session.prepare({count,spike,onStarted(){
      next.abort();
      worker.onmessage(stale(next.id));
    }});
    const again=await warm.start();
    check(!again.cold && again.summary.every((v,i)=>v===complete.summary[i]));
    check(session.recycle() && !session.recycle());
    const restarted=await session.prepare({count,spike,onStarted(){
      worker.onmessage(stale(again.id));
    }});
    const cold=await restarted.start();
    check(cold.cold && cold.id===again.id+1 && cold.summary.every((v,i)=>v===complete.summary[i]));
    const reserved=await session.prepare({count,spike});
    previous=worker.onmessage;
    session.close();
    previous(stale(reserved.id));
    check((await reserved.start()).cancelled);
    check(await session.prepare({count,spike}).then(()=>false,e=>e.message==="Closed"));
    const stats=session.stats();
    check(stats.stale===5 && stats.launches===5 && stats.retired===5 && !stats.pending);
    return {stats,summary:[...complete.summary]};
  }finally{session.close()}
}
