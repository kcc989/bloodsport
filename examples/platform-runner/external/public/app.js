import {attach,capabilities,attachExports,readSelected,Kind} from "./host.js";

const $ = name => document.getElementById(name);
const canvas = document.querySelector("canvas"), ctx = canvas.getContext("2d");
const cfg = $("config"), replay = $("replay"), live = $("live"), notice = $("notice");
const exports = attachExports(), routes = exports.routes();
const api = (await WebAssembly.instantiateStreaming(fetch("./pulse.wasm"))).instance.exports;
const memory = api.blood_alloc(16480,16);
if (!memory) throw Error("Pulse allocation failed");
const log = memory+16, scratch = log+8208, out = scratch+8224;
const bytes = (p,len) => new Uint8Array(api.memory.buffer,p,len);
const read = (p,n,checked) => api.pulse_score(memory,2,p,n,checked,out,3)===1
  ? [...new Uint32Array(api.memory.buffer,out,3)] : null;
const lifetime = new AbortController();
let host, frame, used, key, letter, active=false, origin=0n, full=false, totals=[0,0,0];

const owner=memory+16464, pads=new Uint32Array(0);
const caps=capabilities(canvas), files=typeof FileReader==="function";
let paused=false, padStatus="", firstSample=false;

function schedule() {
  if (!frame && !lifetime.signal.aborted) frame=requestAnimationFrame(render);
}

function receive({kind,a,device,t_ns}) {
  if (kind===Kind.Resize) { schedule(); return; }
  if (kind===Kind.Focus) {
    if (paused) return;
    active=true;
    firstSample=true;
    origin=t_ns;
  } else if (kind===Kind.Blur) {
    if (!active) return;
    active=false;
  } else if (!active || (firstSample && kind===Kind.PadDown)) return;
  schedule();
  if (full) return;
  const edge=api.pulse_action(owner,2,key,kind,a,BigInt(device));
  if (!edge) return;
  const code=edge===Kind.Down || edge===Kind.Up ? key : 0;
  const n=api.pulse_append(log,8208,memory,2,edge,code,t_ns);
  if (!n) { notice.textContent="Recording stopped. Invalid event."; full=true; return; }
  used=n;
  totals=read(log,n,0);
  if (n===8208) { full=true; notice.textContent="256 events recorded. Session full."; }
}

function render() {
  if (active && !full) {
    if (caps.gamepad) host.pollPads();
    firstSample=false;
    const count=host.controllers(pads);
    const status=count>0 ? "South button" : count===0 ? "No standard pad" :
      count===-3 ? "Pad access denied" : "Pad unavailable";
    if (padStatus!==status) {
      padStatus=status;
      $("devices").textContent=(caps.touch?"Tap the strip · ":"")+"Key "+letter+" · "+status;
    }
  }
  // CSS controls layout. Follow display scale even without a CSS resize.
  const ratio=Math.min(window.devicePixelRatio || 1,3);
  const w=Math.round(canvas.clientWidth*ratio), h=Math.round(canvas.clientHeight*ratio);
  if (canvas.width!==w) canvas.width=w;
  if (canvas.height!==h) canvas.height=h;
  const tick=active && !full ? api.pulse_beat(memory,2,origin,host.nowNs()) : 0n;
  const label=letter+" · "+(full?"Full":active?"Live":"Paused")+" · "+
    totals[0]+"/"+totals[1]+" · Beat "+tick;
  if (live.textContent!==label) live.textContent=label;
  ctx.clearRect(0,0,w,h);
  const step=w/9;
  for (let i=0;i<8;i++) {
    ctx.fillStyle=totals[2] && active ? "#ffd780" : active && i<=Number(tick%8n) ? "#96efd0" : "#43576f";
    ctx.fillRect((i+.66)*step,h*.17,step*.68,h*.66);
  }
  frame=0;
  if (active && !full) schedule();
}

$("pause").onclick=()=>{
  // Blur resets held input even if the browser does not focus clicked buttons.
  canvas.blur();
  paused=!paused;
  $("pause").textContent=paused?"Resume":"Pause";
  if (!paused) canvas.focus();
};

cfg.disabled=!ctx || !files;
$("start").disabled=!ctx;
if (cfg.disabled) live.textContent=!ctx ? "Canvas 2D unavailable" : "Local file reads unavailable";
$("start").onclick=()=>start({status:2,bytes:Uint8Array.of(75,52)});
cfg.onchange=async () => {
  if (!cfg.files.length) return;
  cfg.disabled=$("start").disabled=true;
  const selected=await readSelected(cfg.files[0],2,lifetime.signal);
  if (!lifetime.signal.aborted) start(selected);
};
function start(selected) {
  cfg.disabled=$("start").disabled=true;
  if (selected.status===2) bytes(memory,2).set(selected.bytes);
  if (selected.status!==2 || (key=api.pulse_key(memory,2))<0) {
    cfg.disabled=!files; cfg.value=""; $("start").disabled=false;
    notice.textContent="Expected one uppercase letter and one digit 1–9.";
    return;
  }
  $("setup").hidden=true;
  letter=String.fromCharCode(key+61);
  const destination=routes.save_picker ? "Save as available" :
    routes.download ? "Download available" : "In memory only";
  notice.textContent=letter+" at "+String.fromCharCode(selected.bytes[1])+" Hz · "+destination;
  used=api.pulse_begin(log,8208);
  new BigUint64Array(api.memory.buffer,owner,2).fill(0n);
  host=attach(canvas,receive,null,{manageSize:false,keyCodes:["Key"+letter]});
  $("download").disabled=!routes.download;
  $("save").disabled=!routes.save_picker;
  replay.disabled=!files;
  $("pause").disabled=false;
  canvas.focus();
  schedule();
}
function snapshot() {
  bytes(scratch,used).set(bytes(log,used));
  const n=api.pulse_finish(scratch,8220,used);
  if (!n) throw Error("Invalid snapshot");
  return bytes(scratch,n).slice();
}
$("download").onclick=e=>{
  notice.textContent=exports.download(e,"pulse.bsic",snapshot())===-10 ? "Download requested":"Download unavailable";
};
$("save").onclick=async e=>{
  const result=await exports.saveAs(e,"pulse.bsic",snapshot());
  if (!lifetime.signal.aborted) notice.textContent=result>=0 ? "Saved" :
    result===-8?"Cancelled":result===-4?"Permission denied":"Save unavailable";
};
replay.onchange=async ()=>{
  if (!replay.files.length) return;
  replay.disabled=true;
  const file=await readSelected(replay.files[0],8220,lifetime.signal);
  if (lifetime.signal.aborted) return;
  replay.disabled=false;
  replay.value="";
  if (file.status>0) bytes(scratch,file.status).set(file.bytes);
  const result=file.status>0 && read(scratch,file.status,1);
  notice.textContent=result ? "Replay "+result[0]+"/"+result[1] : "Invalid session or key mismatch";
};
function close() {
  if (lifetime.signal.aborted) return;
  lifetime.abort();
  cancelAnimationFrame(frame);
  host?.();
  exports.close();
  api.blood_free(memory,16480);
  for (const control of document.querySelectorAll("input,button")) control.disabled=true;
  live.textContent="Stopped";
  $("devices").textContent="Reload to begin another session.";
}
$("stop").disabled=false;
$("stop").onclick=close;
window.addEventListener("pagehide",event=>{if (!event.persisted) close();});
