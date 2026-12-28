import {init} from "recast-navigation";
import {navigationHost} from "./host.mjs";
import {recipeCache} from "./recipe.mjs";
import {steeringHost} from "./steering.mjs";

const $=id=>document.getElementById(id);
const canvas=document.querySelector("canvas"), ctx=canvas.getContext("2d");
ctx.scale(60,60);
const bytes=async url=>(await fetch(url)).arrayBuffer();
await init();
const host=navigationHost(()=>nav.memory);
const steering=await steeringHost(await bytes("avoid.wasm"),()=>crowd.memory);
async function load(url,env){
  const {instance}=await WebAssembly.instantiate(await bytes(url),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
const nav=await load("nav.wasm",host.imports);
const crowd=await load("group.wasm",steering.imports);
const original=new Uint8Array(await bytes("court.bsn"));
const cache=recipeCache();
const alloc=size=>nav.blood_alloc(size,16)>>>0;
const input=alloc(24), path=alloc(384), meta=alloc(384), costs=alloc(8), edges=alloc(32768);
const ptr=crowd.blood_alloc(6*28,16)>>>0;
const actors=()=>new Float32Array(crowd.memory.buffer,ptr,42);
const floats=(address,count)=>new Float32Array(nav.memory.buffer,address,count);
const words=(address,count)=>new Uint32Array(nav.memory.buffer,address,count);
let arrivals=0, key=0, count=0, mask=3, focus=0, paused=false, frame=0;
const goals=[], previous=new Float32Array(42);
const corridors=new Int32Array(6);
function drop(i){
  if(corridors[i]>0)nav.bs_web_nav_forget_query(key,corridors[i]);
  corridors[i]=0;
}
function restart(){
  for(let i=0;i<6;i++)drop(i);
  mask=Number($("layer").value);
  count=nav.bs_web_nav_lines(key,mask,0,edges,1024);
  if(count<=0)throw Error("Could not extract lines");
  for(let i=0;i<6;i++){
    const left=i%2===0, z=1.5+2*(i>>1);
    actors().set([left?2:14,z+(left?0:.75),0,0,0,0,.22],7*i);
    goals[i]=[left?14:2,z+(left?0:.75)];
  }
  arrivals=0;frame=0;
}
function rebuild(){
  let recipe=original;
  if($("barrier").checked){
    // Insert a ground-only blocker before the ten BSN2 surface tags.
    recipe=new Uint8Array(original.length+24);
    const at=original.length-40;
    recipe.set(original.subarray(0,at));
    recipe.set(original.subarray(at),at+24);
    const view=new DataView(recipe.buffer);
    view.setUint32(16,1,true);
    [6,-1,0,10,1,9.5].forEach((v,i)=>view.setFloat32(at+i*4,v,true));
  }
  const mesh=cache.bake(recipe);
  corridors.fill(0); // Replacement retires every ID of the old generation.
  key=key?host.replace(key,mesh):host.adopt(mesh);
  restart();
}
const height=x=>mask===4?5+x*.25:0;
function line(x,z,u,v,color,width){
  ctx.strokeStyle=color;ctx.lineWidth=width;
  ctx.beginPath();ctx.moveTo(x,z);ctx.lineTo(u,v);ctx.stroke();
}
function tick(advance){
  const state=actors();
  ctx.clearRect(0,0,16,12);
  if(mask===3){
    ctx.fillStyle=$("barrier").checked?"#b54b39":"#69532f";
    ctx.fillRect(6,0,4,$("barrier").checked?9.5:8);
  }
  const f=floats(edges,count*8), u=words(edges,count*8);
  for(let j=0;j<f.length;j+=8){
    const portal=u[j+6]===1;
    if(portal&&!$("portals").checked)continue;
    line(f[j],f[j+2],f[j+3],f[j+5],portal?"#457d95":"#ffb264",portal?.028:.06);
  }
  const route=floats(path,96);
  floats(costs,2).set([1,Number($("cost").value)]);
  let turns=0, unreachable=0;
  for(let i=0;i<6;i++){
    const j=7*i, x=state[j],z=state[j+1], [gx,gz]=goals[i];
    floats(input,6).set([x,height(x),z,gx,height(gx),gz]);
    let n;
    if($("retain").checked){
      if(corridors[i]<=0) corridors[i]=nav.bs_web_nav_plan_query(key,mask,0,.9,input,6,costs,2);
      n=corridors[i]>0?nav.bs_web_nav_follow_query(key,corridors[i],input,3,path,96):0;
      if(n<=0)drop(i);
    }else n=nav.bs_web_nav_detail_query(key,mask,0,.9,input,6,path,96,meta,96,0,costs,2);
    const color=i===focus?"#f1f872":"#bfede6";
    state[j+4]=state[j+5]=0;
    if(n>0){
      turns+=Math.max(0,n-2);
      for(let k=3;k<3*n;k+=3)
        line(route[k-3],route[k-1],route[k],route[k+2],i===focus?color:"#599999",i===focus?.06:.032);
      // Sample-only passing preference near the narrow gap. Reproject after
      // each step. The SDK leaves this bias and progress policy to the app.
      const offset=mask===3 && $("barrier").checked && n>2 && gx>x ? .72 : 0;
      const dx=n>1?route[3]-x:gx-x, dz=n>1?route[5]+offset-z:gz-z;
      const length=Math.max(.15,Math.hypot(dx,dz));
      state[j+4]=dx/length;state[j+5]=dz/length;
      if(Math.hypot(x-gx,z-gz)<.1 && advance){drop(i);arrivals++;goals[i]=[16-gx,gz]}
    }else unreachable++;
    ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,z,.22,0,Math.PI*2);ctx.fill();
  }
  $("status").textContent="Mesh "+key+" · "+count+" edges · "+turns+" turns · "+unreachable+" missing · "+arrivals+" arrivals · frame "+frame;
  if(advance){
    previous.set(state);
    if(!crowd.bs_disc_step(ptr,6))throw Error("Steering failed");
    // Stay on connected ground, even across narrow gaps.
    const next=actors();
    for(let j=0;j<42;j+=7){
      floats(input,6).set([previous[j],height(previous[j]),previous[j+1],next[j],height(next[j]),next[j+1]]);
      if(nav.bs_web_nav_slide_query(key,mask,0,.9,input,6,path,3)!==1)throw Error("Projection failed");
      next[j]=route[0];next[j+1]=route[2];
    }
    frame++;
    return unreachable;
  }
}
rebuild();
$("layer").onchange=()=>{restart();tick(false)};
$("barrier").onchange=()=>{rebuild();tick(false)};
$("reset").onclick=()=>{restart();tick(false)};
$("portals").onchange=()=>tick(false);
$("retain").onchange=$("cost").onchange=()=>{
  for(let i=0;i<6;i++)drop(i);
  tick(false);
};
$("pause").onclick=()=>{paused=!paused;$("pause").textContent=paused?"Resume":"Pause"};
canvas.onclick=e=>{
  const d=canvas.getBoundingClientRect(),state=actors();
  const x=16*(e.clientX-d.left)/d.width,z=12*(e.clientY-d.top)/d.height;
  const distance=i=>Math.hypot(x-state[i*7],z-state[i*7+1]);
  for(let i=0;i<6;i++)if(distance(i)<distance(focus))focus=i;
  tick(false);
};
tick(false);
const timer=setInterval(()=>{if(!paused)tick(true)},50);
addEventListener("pagehide",e=>{
  if(e.persisted)return;
  clearInterval(timer);
  host.closeAll();cache.clear();steering.close();
  crowd.blood_free(ptr,168);
  for(const [address,size] of [[input,24],[path,384],[meta,384],[costs,8],[edges,32768]])
    nav.blood_free(address,size);
});
export function simulate(steps){
  let missing=0;
  for(let i=0;i<steps;i++)missing+=tick(true);
  return {missing,arrivals};
}
