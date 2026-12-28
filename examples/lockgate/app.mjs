import {init} from "recast-navigation";
import {navigationHost} from "./host.mjs";
import {bakeRecipe} from "./recipe.mjs";
import {steeringHost} from "./steering.mjs";

const $=id=>document.getElementById(id);
const bytes=async file=>(await fetch(file)).arrayBuffer();
async function load(file,env={}){
  const {instance}=await WebAssembly.instantiate(await bytes(file),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
await init();
const nav=navigationHost(()=>api.memory);
const avoid=await steeringHost(await bytes("avoid.wasm"),()=>api.memory);
const solver=await load("solver.wasm");
const api=await load("run.wasm",{...solver,...nav.imports,...avoid.imports});
const key=nav.adopt(bakeRecipe(new Uint8Array(await bytes("lock.bsn"))));
const alloc=n=>api.blood_alloc(n*4,16)>>>0;
const data=alloc(20000), stats=alloc(10), stereo=alloc(1920000);
const start=performance.now();
try{
  if(!api.lockgate_run(key,data,20000,stats,10))throw Error("Simulation failed");
}finally{nav.closeAll();avoid.close()}
export const elapsed=performance.now()-start;
export const report=[...new Float32Array(api.memory.buffer,stats,10)];
export const trace=new Float32Array(api.memory.buffer,data,20000).slice();
export function mix(ear,right,source=trace){
  if(source.length!==20000)throw Error("Expected 1000 steps");
  new Float32Array(api.memory.buffer,data,20000).set(source);
  if(!api.lockgate_sound(data,20000,ear,right,stereo,1920000))throw Error("Audio failed");
  return new Float32Array(api.memory.buffer,stereo,1920000);
}

const player=document.querySelector("audio");
const context=document.querySelector("canvas").getContext("2d");
const colors=["#ef984d","#91d6ba","#9abaf8","#e493ae"];
const circle=(x,z,r,color)=>{
  context.fillStyle=color;context.beginPath();context.arc(x,z,r,0,Math.PI*2);context.fill();
};
context.scale(50,50);
let url,ear=12,direction=1;
function draw(){
  const frame=Math.min(999,Math.floor(player.currentTime*50));
  const c=context;
  c.clearRect(0,0,24,10);
  c.fillStyle="#233b43";
  c.fillRect(0,0,14,10);c.fillRect(16,0,8,10);
  c.fillStyle="#537582";c.fillRect(14,4.1,2,1.8);
  c.fillStyle="#101f2a";c.fillRect(5,3,2,4);
  c.fillStyle="#e97154";c.fillRect(10.9,0,.2,frame<285?10:.4);
  circle(ear,7,.2,"#f2c57c");
  c.fillStyle="#f2c57c";c.fillRect(ear-.03,7,.06,-direction*.65);
  let arrived=0,crossing=0,held=0;
  for(let i=0;i<4;i++){
    const at=(frame*4+i)*5,x=trace[at],z=trace[at+2];
    const stage=trace[at+3];
    if(stage===1)crossing++;
    if(stage===3)arrived++;
    if(trace[at+4])held++;
    c.strokeStyle=colors[i];c.lineWidth=.046;c.beginPath();
    for(let j=Math.max(0,frame-90);j<=frame;j++){
      const p=(4*j+i)*5;c.lineTo(trace[p],trace[p+2]);
    }
    c.stroke();
    circle(22,3.2+i*1.2,.12,colors[i]);
    circle(x,z,.31,trace[at+4]?"#ff5226":"#122b37");
    circle(x,z,.25,colors[i]);
  }
  $("status").textContent=(frame/50).toFixed(2)+" s · Gate "+(frame<285?"closed":"open")+" · "+held+" held · "+crossing+" crossing · "+arrived+"/4 arrived";
}
function remix(){
  ear=$("ear").valueAsNumber;
  direction=$("flip").checked?-1:1;
  const pcm=mix(ear,direction);
  const wav=new ArrayBuffer(44+pcm.length*2),v=new DataView(wav);
  const label=(offset,text)=>new Uint8Array(wav,offset,text.length).set(new TextEncoder().encode(text));
  label(0,"RIFF");v.setUint32(4,wav.byteLength-8,true);label(8,"WAVEfmt ");
  v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,2,true);
  v.setUint32(24,48000,true);v.setUint32(28,192000,true);v.setUint16(32,4,true);
  v.setUint16(34,16,true);label(36,"data");v.setUint32(40,wav.byteLength-44,true);
  for(let i=0;i<pcm.length;i++)v.setInt16(44+2*i,Math.round(pcm[i]*32767),true);
  const at=player.currentTime,playing=!player.paused;
  if(url)URL.revokeObjectURL(url);
  url=URL.createObjectURL(new Blob([wav],{type:"audio/wav"}));
  player.onloadedmetadata=()=>{player.currentTime=at<20?at:0;draw()};
  player.src=url;
  if(playing)player.play().catch(()=>{});
  draw();
}
let request;
function update(){draw();if(!player.paused)request=requestAnimationFrame(update)}
player.onplay=()=>{cancelAnimationFrame(request);update()};
player.ontimeupdate=player.onseeked=draw;
$("render").onclick=remix;
$("report").textContent=report[0]+" corridor queries · "+report[2]+" avoidance adjustments · "+report[3]+" gate contacts · "+report[4]+" body contacts · "+report[5]+" bridge contacts · "+report[6]+" acknowledgements. Contacts count touching pairs per tick.";
remix();
$("render").disabled=false;
