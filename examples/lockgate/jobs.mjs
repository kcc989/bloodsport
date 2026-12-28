// A reservation owns the slot from prepare() until completion or abort.
// No backlog. A failed or cancelled worker is replaced on the next prepare.
export function createJobs(spawn=()=>new Worker(new URL("./job.mjs",import.meta.url),{type:"module"})){
  let worker=null,current=null,closed=false,sequence=0,launches=0,retired=0,stale=0;
  function retire(){
    if(!worker)return;
    worker.terminate();
    worker=null;
    retired++;
  }
  // The caller can bound retention at a job boundary without resetting IDs.
  function recycle(){
    if(current || !worker)return false;
    retire();
    return true;
  }
  function close(){
    closed=true;
    current?.abort();
    retire();
  }
  async function prepare({count,spike,topology=false,signal,onStarted}){
    if(closed || current)throw Error(closed?"Closed":"Busy");
    if(!Number.isInteger(count)||count<50||count>200||
       typeof topology!=="boolean" || (topology ? spike!==undefined :
         !Number.isInteger(spike)||spike<2049||spike>131072))
      throw RangeError("Invalid job");
    if(sequence===Number.MAX_SAFE_INTEGER)throw Error("Job IDs exhausted");
    const id=++sequence;
    const cold=!worker;
    if(cold){worker=spawn();launches++}
    const owner=worker;
    let ready,finish,sent=false,started=false;
    const prepared=new Promise(resolve=>{ready=resolve});
    const result=new Promise(resolve=>{finish=resolve});
    function settle(value){
      if(current?.id!==id)return;
      current=null;
      clearTimeout(timer);
      signal?.removeEventListener("abort",abort);
      // Drop per-request handlers and callbacks while the worker is idle.
      owner.onmessage=null;
      owner.onerror=owner.onmessageerror=()=>{if(worker===owner && !current)retire()};
      if(!value.summary)retire();
      ready(false);
      finish(value);
    }
    function abort(){settle({id,cancelled:true})}
    function fail(error){settle({id,error})}
    current={id,abort};
    const timer=setTimeout(()=>fail("Worker timeout"),15000);
    owner.onerror=e=>{
      if(worker!==owner)return;
      if(current?.id===id)fail(e.message||"Worker failed");
      else if(!current)retire();
    };
    owner.onmessageerror=owner.onerror;
    owner.onmessage=({data})=>{
      if(current?.id!==id || worker!==owner){stale++;return}
      if(cold && !sent && data?.type==="ready"){ready(true);return}
      if(data?.id!==id){stale++;return}
      if(!sent){fail("Premature reply");return}
      if(data.type==="started" && !started){
        started=true;
        try{onStarted?.()}catch(e){fail(String(e))}
        return;
      }
      const {summary,ms,bytes}=data;
      if(!started || data.type!=="done" || !(summary instanceof Float32Array) ||
          summary.length!==(topology?42:18) || !summary.every(Number.isFinite) ||
          (topology && (summary[21]!==1 || summary[25]!==1 || summary[35]!==2)) ||
          summary[0]!==count || summary[17]!==count || !(ms>0 && Number.isFinite(ms)) ||
          !Array.isArray(bytes) || bytes.length!==2 || !bytes.every(n=>Number.isSafeInteger(n)&&n>0)){
        fail("Invalid worker reply");
        return;
      }
      settle({id,summary,ms,bytes,cold});
    };
    signal?.addEventListener("abort",abort,{once:true});
    if(signal?.aborted)abort();
    if(!cold)ready(true);
    if(!await prepared){
      const failure=await result;
      if(failure.error)throw Error(failure.error);
    }
    return {id,abort,start(){
      if(sent)throw Error("Job already dispatched");
      sent=true;
      if(current?.id===id){
        try{owner.postMessage({id,count,spike,topology})}catch(e){fail(String(e))}
      }
      return result;
    }};
  }
  return {prepare,recycle,close,stats:()=>({closed,launches,retired,stale,pending:current?.id??null})};
}
