// A worker owns one mesh and one scratch slot. Each call opens and closes
// its own Rapier world and paths. Never transfer views into live WASM memory.
import {create} from "./worker/engine.mjs";

const {api,key,alloc,memoryBytes}=await create();
const ptr=alloc(18);
self.onmessage=({data:{id,count,spike}})=>{
  self.postMessage({id,type:"started"});
  const start=performance.now();
  if(!api.lockgate_job(key,count,spike,ptr,18))throw Error("Incomplete simulation");
  const summary=new Float32Array(api.memory.buffer,ptr,18).slice();
  self.postMessage({id,type:"done",summary,ms:performance.now()-start,bytes:memoryBytes()},[summary.buffer]);
};
self.postMessage({type:"ready"});
