// One job per private instance. Neither solver handles nor PCM cross this port.
import {create} from "./worker/engine.mjs";

const engine=await create();
self.onmessage=({data:{count,spike}})=>{
  self.onmessage=null;
  const {api,key,alloc}=engine;
  const ptr=alloc(18);
  self.postMessage("started");
  const start=performance.now();
  try {
    if(!api.lockgate_job(key,count,spike,ptr,18))throw Error("Incomplete simulation");
    const summary=new Float32Array(api.memory.buffer,ptr,18).slice();
    self.postMessage({summary,ms:performance.now()-start},[summary.buffer]);
  }finally{engine.close()}
};
self.postMessage("ready");
