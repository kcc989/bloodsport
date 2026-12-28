const get=id=>document.getElementById(id);
const fields=[
  ["rate","Simulation","Hz",60,30,120],["push","Left impulse","N·s",4,6],
  ["kg","Sphere mass","kg",2,4],["inertia","Sphere inertia","kg·m²",.25,1],
  ["ground","Ground acceleration","m/s²",12,6],["air","Air acceleration","m/s²",1,5],
  ["brake","Braking","m/s²",6,12],["grade","Slope","°",10,0]
];
for (const [id,title,unit,...options] of fields) {
  const label=document.createElement("label"), select=document.createElement("select");
  select.id=id;
  for (const n of options) select.add(new Option(n+" "+unit,n));
  label.append(title,select);
  get("settings").append(label);
}
async function load(file,env={}) {
  const {instance}=await WebAssembly.instantiateStreaming(fetch(file),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
const app=await load("workshop.wasm",await load("solver.wasm"));
const c=document.querySelector("canvas").getContext("2d");
c.setTransform(2,0,0,2,0,0);
const ink="#142b35",paper="#f4f2e9",aqua="#64e2cc",gold="#ffb267",grid="#304b55";
let reference=[], rows=[], rate=60, frame=0, playing=true, start=performance.now();
const knobs=fields.slice(1);
const current=()=>Object.fromEntries(knobs.map(([id])=>[id,Number(get(id).value)]));
let pinned=current();
function replay({kg,inertia,push,ground,air,brake,grade}) {
  const n=rate*36, ptr=app.blood_alloc(n*4,16);
  if (!ptr) throw Error("Trace allocation");
  try {
    if (app.workshop_tune(rate,kg,inertia,push,ground,air,brake,grade,ptr,n)!==3*rate) throw Error("Simulation");
    const data=new Float32Array(app.memory.buffer,ptr,n);
    return Array.from({length:3*rate},(_,i)=>Array.from(data.subarray(i*12,i*12+12)));
  } finally { app.blood_free(ptr,n*4); }
}
function landing(trace) {
  return trace.findIndex((r,i)=>i>=rate/2 && r[3]);
}
function summary(trace) {
  const elapsed=i=>i<0?"—":((i+1-rate/2)/rate).toFixed(3)+" s";
  const last=trace.at(-1);
  return [elapsed(landing(trace)),elapsed(trace.findIndex((r,i)=>i>=rate/2 && r[2]>=2.75)),
    (last[0]-trace[2*rate-1][0]).toFixed(3)+" m",last[4].toFixed(3)+" m"];
}
function simulate() {
  const seconds=(frame+1)/rate;
  rate=Number(get("rate").value);
  reference=replay(pinned);
  const settings=current();
  rows=replay(settings);
  const ref=summary(reference), values=summary(rows);
  const labels=["Back on support","Back to 2.75 m/s","Braking travel · X","Sphere travel · X"];
  get("metrics").replaceChildren(...labels.map((label,i)=>{
    const item=document.createElement("div"), number=document.createElement("strong");
    const base=document.createElement("span");
    number.textContent=values[i];
    base.textContent="Ref  "+ref[i];
    item.append(label,number,base);
    return item;
  }));
  const changes=knobs.filter(([id])=>pinned[id]!==settings[id])
    .map(([id,title,unit])=>title+" "+pinned[id]+" "+unit);
  get("note").textContent="Grey reference · "+(changes.join(" · ") || "Same settings as current")+
    ". Times start at the impulse.";
  get("time").max=rows.length-1;
  seek(Math.max(0,Math.round(seconds*rate)-1),playing);
}
function restore(pair) {
  if (pair.version!==1 || !fields[0].slice(3).includes(pair.rate)) throw Error("Preset version or rate");
  for (const [id,,, ...options] of knobs) {
    if (!options.includes(pair.reference[id]) || !options.includes(pair.current[id])) throw Error(id);
  }
  pinned=pair.reference;
  get("rate").value=pair.rate;
  for (const [id] of knobs) get(id).value=pair.current[id];
  simulate();
}
get("pin").onclick=()=>{ pinned=current(); simulate(); };
get("swap").onclick=()=>restore({version:1,rate,reference:current(),current:pinned});
get("impact").onclick=()=>seek(rate/2,false);
get("land").onclick=()=>seek(landing(rows),false);
get("save").onclick=()=>{
  const data=JSON.stringify({version:1,rate,reference:pinned,current:current()},null,2);
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([data],{type:"application/json"}));
  link.download="motion-pair.json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
get("load").onclick=()=>get("file").click();
get("file").onchange=async event=>{
  const file=event.target.files[0];
  if (!file) return;
  try { restore(JSON.parse(await file.text())); }
  catch { get("note").textContent="Choose a version 1 motion pair with supported settings."; }
  event.target.value="";
};
function line(x,y,u,v,color,width=1) {
  c.beginPath(); c.moveTo(x,y); c.lineTo(u,v);
  c.strokeStyle=color; c.lineWidth=width; c.stroke();
}
function dot(x,y,r,color) {
  c.beginPath(); c.arc(x,y,r,0,Math.PI*2); c.fillStyle=color; c.fill();
}
function text(x,y,s,color=paper) {
  c.fillStyle=color; c.font="600 16px system-ui"; c.fillText(s,x,y);
}
function draw() {
  const r=rows[frame], a=Number(get("grade").value)*Math.PI/180;
  c.fillStyle=ink; c.fillRect(0,0,1050,290);
  for (let x=52;x<1020;x+=52) line(x,53,x,228,grid);
  line(568,0,568,290,grid,2);
  text(24,32,"01    CAPSULE   /   2 kg virtual mass",aqua);
  text(592,32,"02    FREE SPHERE   /   zero gravity",gold);
  const floor=(x,angle=a)=>224-52*(x*Math.tan(angle)+.2/Math.cos(angle)-.2);
  const slope=pinned.grade*Math.PI/180;
  if (slope!==a) line(24,floor(-1,slope),544,floor(9,slope),"#637881",2);
  line(24,floor(-1),544,floor(9),"#8ba5a9",3);
  const at=row=>[76+52*row[0],224-52*row[1]];
  const ref=reference[frame];
  for (let i=1;i<reference.length;i++) line(...at(reference[i-1]),...at(reference[i]),"#637881",2);
  c.lineCap="round";
  const [rx,ry]=at(ref);
  line(rx,ry-39,rx,ry+39,"#637881",26);
  line(rx,ry-39,rx,ry+39,ink,21);
  // Twenty dots per second. At 30 Hz adjacent dots span 1 or 2 samples.
  for (let dotIndex=0;dotIndex<60;dotIndex++) {
    const i=Math.floor(dotIndex*rate/20);
    dot(...at(rows[i]),2.5,i<=frame?aqua:"#749fa4");
  }
  const [x,y]=at(r);
  c.lineCap="round";
  line(x,y-39,x,y+39,aqua,26);
  line(x,y-39,x,y+39,ink,16);
  c.lineCap="butt";
  text(24,265,(r[11]?"Held":r[3]?"Supported":"Airborne")+"   /   X speed  "+r[2].toFixed(2)+" m/s");
  const sx=988+52*r[4], sy=144;
  line(598,sy,988,sy,grid,3);
  line(988,sy-34,988,sy+34,paper,2);
  const origin=988+52*ref[4];
  dot(origin,sy,26,"#637881"); dot(origin,sy,23,ink);
  dot(sx,sy,26,gold); dot(sx,sy,19,ink);
  line(sx,sy,sx+23*(1-2*r[7]**2),sy-46*r[7]*r[8],gold,5);
  c.lineCap="round";
  line(origin+28*(1-2*ref[7]**2),sy-56*ref[7]*ref[8],
       origin+36*(1-2*ref[7]**2),sy-72*ref[7]*ref[8],"#a9bbbf",4);
  c.lineCap="butt";
  text(592,265,"X speed  "+r[5].toFixed(2)+" m/s     Spin  "+r[6].toFixed(2)+" rad/s");
  text(290,265,"ΔX  "+(r[0]-ref[0]).toFixed(3)+" m",aqua);
  get("clock").value=((frame+1)/rate).toFixed(2)+" s";
  get("time").value=frame;
  get("play").textContent=playing?"Pause":"Play";
}
function seek(i,play) {
  frame=i; playing=play;
  start=performance.now()-frame*1000/rate;
  draw();
}
get("settings").onchange=simulate;
get("time").oninput=()=>seek(+get("time").value,false);
get("play").onclick=()=>seek(frame,!playing);
get("restart").onclick=()=>seek(0,true);
function animate(now) {
  if (playing) { frame=Math.floor(Math.max(0,now-start)*rate/1000)%rows.length; draw(); }
  requestAnimationFrame(animate);
}
simulate();
window.tuningTrace=()=>rows;
window.referenceTrace=()=>reference;
requestAnimationFrame(animate);

// Offline comparison for cadence.py. The driver owns the timestamps and opens
// a dedicated page. Each frame draws only the most recently completed tick.
export function paintCadence(pair,times) {
  restore(pair);
  playing=false;
  function run({kg,inertia,push,ground,air,brake,grade}) {
    const count=39*rate, bytes=4*(count+times.length);
    const ptr=app.blood_alloc(bytes,16);
    if (!ptr) throw Error("Cadence allocation");
    try {
      const input=ptr+4*count;
      new Uint32Array(app.memory.buffer,input,times.length).set(times);
      const n=app.workshop_cadence(rate,kg,inertia,push,ground,air,brake,grade,
        input,times.length,ptr,count);
      if (n!==3*rate) throw Error("Incomplete cadence");
      const data=new Float32Array(app.memory.buffer,ptr,count);
      return Array.from({length:n},(_,i)=>Array.from(data.subarray(i*13,i*13+13)));
    } finally { app.blood_free(ptr,bytes); }
  }
  reference=run(pair.reference);
  rows=run(pair.current);
  const presented=[];
  let done=0;
  for (const stamp of times.slice(3)) {
    while (done<rows.length && rows[done][12]<=stamp) done++;
    if (done) { frame=done-1; draw(); }
    else c.clearRect(0,0,1050,290);
    presented.push(done);
  }
  return {reference, current:rows, presented};
}
