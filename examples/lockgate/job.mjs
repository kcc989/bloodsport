// A worker owns one mesh and one scratch slot. Each call opens and closes
// its own Rapier world and paths. Never transfer views into live WASM memory.
import {create} from "./worker/engine.mjs";

const engine=await create({},true);
const {api,alloc,memoryBytes}=engine;
const ptr=alloc(42);
self.onmessage=({data:{id,count,spike,topology}})=>{
  self.postMessage({id,type:"started"});
  const start=performance.now();
  // A close/reopen pair consumes two mesh generations.
  const size=topology?42:18;
  const ok=topology?api.lockgate_works(engine.key,count,4,3,ptr,size)
                   :api.lockgate_job(engine.key,count,spike,ptr,size);
  if(!ok)throw Error("Incomplete simulation");
  const summary=new Float32Array(api.memory.buffer,ptr,size).slice();
  self.postMessage({id,type:"done",summary,ms:performance.now()-start,bytes:memoryBytes()},[summary.buffer]);
};
self.postMessage({type:"ready"});
