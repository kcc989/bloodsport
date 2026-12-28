import {attach,attachExports,readSelected,Kind} from "./host.js";

const $ = name => document.getElementById(name);
const canvas = document.querySelector("canvas"), ctx = canvas.getContext("2d");
const cfg = $("config"), replay = $("replay"), live = $("live"), notice = $("notice");
const exports = attachExports(), routes = exports.routes();
const api = (await WebAssembly.instantiateStreaming(fetch("./pulse.wasm"))).instance.exports;
const memory = api.blood_alloc(16464,16);
if (!memory) throw Error("Pulse allocation failed");
const log = memory+16, scratch = log+8208, out = scratch+8224;
const bytes = (p,len) => new Uint8Array(api.memory.buffer,p,len);
const read = (p,n,checked) => api.pulse_score(memory,2,p,n,checked,out,3)===1
  ? [...new Uint32Array(api.memory.buffer,out,3)] : null;
const lifetime = new AbortController();
let host, frame, used, key, letter, active=false, origin=0n, full=false, totals=[0,0,0];

function receive({kind,a,t_ns}) {
  if (kind===Kind.Focus) { active=true; origin=t_ns; }
  else if (kind===Kind.Blur) active=false;
  else if (!active || (kind!==Kind.Down && kind!==Kind.Up) || a!==key) return;
  if (full) return;
  const n = api.pulse_append(log,8208,memory,2,kind,a,t_ns);
  if (!n) { notice.textContent="Recording stopped. Invalid event."; full=true; return; }
  used=n;
  totals=read(log,n,0);
  if (n===8208) { full=true; notice.textContent="256 events recorded. Export this session."; }
}

function render() {
  const tick = active ? api.pulse_beat(memory,2,origin,host.nowNs()) : 0n;
  live.textContent = letter+" · "+(full?"Full":active?"Live":"Paused")+" · "+
    totals[0]+"/"+totals[1]+" · Beat "+tick;
  ctx.clearRect(0,0,canvas.width,canvas.height);
  ctx.fillStyle = totals[2] ? "#ffd780" : "#b4efcc";
  ctx.fillRect(0,0,canvas.width*(Number(tick%8n)+1)/8,canvas.height);
  frame=requestAnimationFrame(render);
}

cfg.disabled=!ctx || typeof FileReader!=="function";
if (cfg.disabled) live.textContent=!ctx ? "Canvas 2D unavailable" : "Local file reads unavailable";
cfg.onchange=async () => {
  if (!cfg.files.length) return;
  cfg.disabled=true;
  const selected=await readSelected(cfg.files[0],2,lifetime.signal);
  if (lifetime.signal.aborted) return;
  if (selected.status===2) bytes(memory,2).set(selected.bytes);
  if (selected.status!==2 || (key=api.pulse_key(memory,2))<0) {
    cfg.disabled=false; cfg.value="";
    notice.textContent="Expected one uppercase letter and one digit 1–9.";
    return;
  }
  letter=String.fromCharCode(key+61);
  const destination=routes.save_picker ? "Save as available" :
    routes.download ? "Download available" : "In memory only";
  notice.textContent=letter+" at "+String.fromCharCode(selected.bytes[1])+" Hz · "+destination;
  used=api.pulse_begin(log,8208);
  host=attach(canvas,receive,null,{keyCodes:["Key"+letter]});
  $("download").disabled=!routes.download;
  $("save").disabled=!routes.save_picker;
  replay.disabled=false;
  canvas.focus();
  render();
};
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
  api.blood_free(memory,16464);
  for (const control of document.querySelectorAll("input,button")) control.disabled=true;
  live.textContent="Stopped";
}
$("stop").disabled=false;
$("stop").onclick=close;
window.addEventListener("pagehide",event=>{if (!event.persisted) close();});
