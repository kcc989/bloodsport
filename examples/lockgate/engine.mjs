import {init} from "recast-navigation";
import {navigationHost} from "./host.mjs";
import {bakeRecipe} from "./recipe.mjs";
import {steeringHost} from "./steering.mjs";


const bytes=async file=>(await fetch(file)).arrayBuffer();
async function load(file,env={}){
  const {instance}=await WebAssembly.instantiate(await bytes(file),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
await init();
export async function create(callbacks={}){
  let api;
  const nav=navigationHost(()=>api.memory);
  const avoid=await steeringHost(await bytes("avoid.wasm"),()=>api.memory);
  const solver=await load("solver.wasm");
  function close(){nav.closeAll();avoid.close()}
  try {
    api=await load("run.wasm",{
      lockgate_submit:()=>0,lockgate_prepare:()=>0,...callbacks,
      ...solver,...nav.imports,...avoid.imports
    });
    const key=nav.adopt(bakeRecipe(new Uint8Array(await bytes("lock.bsn"))));
    const alloc=n=>api.blood_alloc(n*4,16)>>>0;
    const replacement=async()=>nav.adopt(bakeRecipe(new Uint8Array(await bytes("next.bsn"))));
    return {api,key,replacement,alloc,data:alloc(20000),stats:alloc(10),close};
  }catch(error){close();throw error}
}
