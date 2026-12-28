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
function replay(kg,inertia,push,ground,air,brake,grade) {
  const n=rate*36, ptr=app.blood_alloc(n*4,16);
  if (!ptr) throw Error("Trace allocation");
  try {
    if (app.workshop_tune(rate,kg,inertia,push,ground,air,brake,grade,ptr,n)!==3*rate) throw Error("Simulation");
    const data=new Float32Array(app.memory.buffer,ptr,n);
    return Array.from({length:3*rate},(_,i)=>Array.from(data.subarray(i*12,i*12+12)));
  } finally { app.blood_free(ptr,n*4); }
}
function simulate() {
  const val=id=>Number(get(id).value);
  const seconds=frame/rate;
  rate=val("rate");
  if (reference.length!==rate*3) reference=replay(2,.25,4,12,1,6,10);
  rows=replay(val("kg"),val("inertia"),val("push"),val("ground"),val("air"),val("brake"),val("grade"));
  const first=test=>{
    const i=rows.slice(rate/2).findIndex(test);
    return i<0?"—":((i+1)/rate).toFixed(3)+" s";
  };
  const last=rows.at(-1);
  const metrics=[
    ["Back on support",first(r=>r[3])],["Back to 2.75 m/s",first(r=>r[2]>=2.75)],
    ["Braking travel · X",(last[0]-rows[2*rate-1][0]).toFixed(3)+" m"],
    ["Sphere travel · X",last[4].toFixed(3)+" m"]
  ];
  get("metrics").replaceChildren(...metrics.map(([label,value])=>{
    const item=document.createElement("div"), number=document.createElement("strong");
    number.textContent=value;
    item.append(label,number);
    return item;
  }));
  get("time").max=rows.length-1;
  seek(Math.min(rows.length-1,Math.round(seconds*rate)),playing);
}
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
  const floor=x=>224-52*(x*Math.tan(a)+.2/Math.cos(a)-.2);
  line(24,floor(-1),544,floor(9),"#8ba5a9",3);
  const at=row=>[76+52*row[0],224-52*row[1]];
  const ref=reference[frame];
  for (let i=1;i<reference.length;i++) line(...at(reference[i-1]),...at(reference[i]),"#637881",2);
  c.lineCap="round";
  const [rx,ry]=at(ref);
  line(rx,ry-39,rx,ry+39,"#637881",26);
  line(rx,ry-39,rx,ry+39,ink,21);
  for (let i=0;i<rows.length;i+=Math.max(1,rate/20))
    dot(...at(rows[i]),2.5,i<=frame?aqua:"#749fa4");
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
requestAnimationFrame(animate);
