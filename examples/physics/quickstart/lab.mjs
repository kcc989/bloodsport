const byId = id => document.getElementById(id);
const brake = byId("brake"), turn = byId("turn"), gate = byId("gate"), time = byId("time");
async function load(file, env = {}) {
  const {instance} = await WebAssembly.instantiateStreaming(fetch(file), {env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
const solver = await load("solver.wasm"), app = await load("workshop.wasm", solver);
let rows, playing = true, frame = 0, start = performance.now();
function simulate() {
  const ptr = app.blood_alloc(3120*4,16);
  if (!ptr) throw Error("Trace allocation");
  try {
    const streaming = gate.ariaPressed === "true";
    if (app.workshop_lab(+brake.value, +streaming, turn.value*Math.PI/180, ptr, 3120) !== 240)
      throw Error("Motion replay");
    const data = new Float32Array(app.memory.buffer,ptr,3120);
    rows = Array.from({length:240}, (_,i) => Array.from(data.subarray(i*13,i*13+13)));
    byId("braking").value = brake.value+" m/s²";
    byId("turning").value = turn.value+"°/s";
    gate.textContent = streaming ? "On   /   1.5 to 3 s" : "Off   /   clear lane";
    draw();
  } finally { app.blood_free(ptr,3120*4); }
}

const ink="#142b35", paper="#f4f2e9", grid="#304b55", aqua="#64e2cc", gold="#ffb267";
function panel(id) {
  const canvas = byId(id), c = canvas.getContext("2d");
  c.setTransform(2,0,0,2,0,0);
  c.fillStyle=ink;
  c.fillRect(0,0,canvas.width/2,314);
  return {
    text(x,y,s,color=paper,size=14) {
      c.font="600 "+size+"px system-ui"; c.fillStyle=color; c.fillText(s,x,y);
    },
    dot(x,y,r,color) {
      c.beginPath(); c.arc(x,y,r,0,2*Math.PI); c.fillStyle=color; c.fill();
    },
    line(x,y,u,v,color,width=1) {
      c.beginPath(); c.moveTo(x,y); c.lineTo(u,v); c.lineWidth=width; c.strokeStyle=color; c.stroke();
    }
  };
}
function draw() {
  const r=rows[frame], lane=panel("lane"), arm=panel("arm");
  lane.text(22,32,"01    TRAVEL   /   TOP",aqua);
  lane.text(612,32,"1 m grid");
  for (let i=0;i<=10;i++) {
    lane.line(54+60*i,50,54+60*i,275,grid);
    if (!(i%2)) lane.text(50+60*i,298,i,paper,12);
  }
  for (let y=49;y<275;y+=60) lane.line(20,y,690,y,grid);
  if (gate.ariaPressed==="true" && frame>=90 && frame<180) {
    lane.line(384,64,384,154,gold,12);
    lane.text(401,85,"Barrier",gold);
  }
  const xy = p => [54+p[0]*60,109+p[5]*60];
  for (let i=0;i<240;i+=3) lane.dot(...xy(rows[i]),3,"#749fa4");
  for (let i=1;i<=frame;i++) lane.line(...xy(rows[i-1]),...xy(rows[i]),aqua,5);
  const [x,y]=xy(r);
  lane.dot(x,y,15,aqua); lane.dot(x,y,9,ink);
  lane.line(x,y,x+24*r[7],y+24*r[8],paper,4);
  lane.text(22,242,"Speed   "+Math.hypot(r[1],r[6]).toFixed(2)+" m/s",paper,17);
  lane.text(22,267,"Stop distance   "+(rows[89][0]-rows[59][0]).toFixed(3)+" m");
  arm.text(22,32,"02    ARM   /   FRONT",gold);
  arm.line(155,68,155,253,grid,2);
  arm.line(114,59,196,59,"#50656a",17);
  const elbow=[155+r[9]*90,338-r[10]*90], tip=[155+r[11]*90,338-r[12]*90];
  for (let i=Math.max(frame-56,0);i<frame;i+=2)
    arm.dot(155+rows[i][11]*90,338-rows[i][12]*90,2,"#a47957");
  arm.line(155,68,...elbow,gold,15);
  arm.line(...elbow,...tip,gold,15);
  for (const p of [[155,68],elbow,tip]) {
    arm.dot(...p,11,paper); arm.dot(...p,6,ink);
  }
  arm.text(22,290,"Upper hinge    "+(r[3]*180/Math.PI).toFixed(1)+"°",paper,16);
  byId("counter").value="60 Hz     "+(frame+1)+" / 240";
  byId("clock").value=((frame+1)/60).toFixed(2)+" s";
  byId("play").textContent=playing?"Pause":"Play";
  time.value=frame;
}

function seek(i, run=false) {
  frame=(i+240)%240; playing=run;
  start=performance.now()-frame*1000/60;
  draw();
}
for (const input of [brake,turn]) input.oninput=simulate;
for (const button of document.querySelectorAll("[data-delta]")) button.onclick=()=>{
  button.parentElement.querySelector("input").stepUp(+button.dataset.delta);
  simulate();
};
gate.onclick=()=>{ gate.ariaPressed=String(gate.ariaPressed!=="true"); simulate(); };
time.oninput=()=>seek(+time.value);
byId("play").onclick=()=>seek(frame,!playing);
document.onkeydown=e=>{
  if (e.target.matches("input, button") && !["b","r"].includes(e.key)) return;
  if (e.code==="Space") { e.preventDefault(); seek(frame,!playing); }
  if (e.key==="ArrowLeft") seek(frame-1);
  if (e.key==="ArrowRight") seek(frame+1);
  if (e.key==="b") gate.click();
  if (e.key==="r") seek(0,playing);
};
function animate(now) {
  if (playing) { frame=Math.floor(Math.max(0,now-start)*.06)%240; draw(); }
  requestAnimationFrame(animate);
}
simulate();
window.workshopTrace=()=>rows;
requestAnimationFrame(animate);
