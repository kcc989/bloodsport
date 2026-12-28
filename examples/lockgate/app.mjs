import {create} from "./engine.mjs";
import {paint} from "./paint.mjs";
const $=id=>document.getElementById(id);
const {api,key,alloc,data,stats,close}=await create();
const stereo=alloc(1920000);
const start=performance.now();
try{
  if(!api.lockgate_run(key,0,data,20000,stats,10))throw Error("Simulation failed");
}finally{close()}
export const elapsed=performance.now()-start;
export const report=[...new Float32Array(api.memory.buffer,stats,10)];
export const trace=new Float32Array(api.memory.buffer,data,20000).slice();
export function mix(ear,right,source=trace){
  if(source.length!==20000)throw Error("Expected 1000 steps");
  new Float32Array(api.memory.buffer,data,20000).set(source);
  if(!api.lockgate_sound(data,20000,ear,right,0,stereo,1920000))throw Error("Audio failed");
  return new Float32Array(api.memory.buffer,stereo,1920000);
}

const player=document.querySelector("audio");
let url,ear=12,direction=1;
function draw(){paint(trace,Math.min(999,Math.floor(player.currentTime*50)),ear,direction)}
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
