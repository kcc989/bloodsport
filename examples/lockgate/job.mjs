// A worker owns one mesh and one scratch slot. Each call opens and closes
// its own Rapier world and paths. Never transfer views into live WASM memory.
import {create} from "./worker/engine.mjs";

import {Raw} from "./node_modules/@recast-navigation/core/dist/index.mjs";

// The pinned WebIDL runtime indexes wrappers by WASM address. Only this
// private worker touches these caches. No queries or borrowed views span
// jobs. Detour still owns its mesh and Recast freed its intermediates.
// Drop JS references only. Never call a destructor on borrowed storage.
function forgetViews(){
  const m=Raw.Module;
  for(const type of [m.dtLink,m.dtMeshTile,m.dtMeshHeader,m.dtPoly,m.dtOffMeshConnection,
      m.rcHeightfield,m.rcCompactHeightfield,m.rcContourSet,m.rcPolyMesh,
      m.rcPolyMeshDetail,m.rcChunkyTriMeshNode]){
    if(!type)throw Error("Unsupported Recast wrapper");
    const cache=m.getCache(type);
    for(const address of Object.keys(cache))if(address!=="0")delete cache[address];
  }
}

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
  forgetViews();
  const summary=new Float32Array(api.memory.buffer,ptr,size).slice();
  self.postMessage({id,type:"done",summary,ms:performance.now()-start,bytes:memoryBytes()},[summary.buffer]);
};
self.postMessage({type:"ready"});
