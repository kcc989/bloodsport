const $ = id => document.getElementById(id);
const canvas = document.querySelector("canvas"), ctx = canvas.getContext("2d");
const external = new URLSearchParams(location.search).has("external");
const files = ["CesiumMan","RiggedFigure","Fox"];
const read = file=>fetch(file).then(r=>r.arrayBuffer());
const [wasm,blend,ease,...clips] = await Promise.all([
  WebAssembly.instantiateStreaming(fetch("view.wasm"),{env:{}}),
  read("blend.json"),read("ease.json"),
  ...files.map(name=>read(name+(external?".gltf":".glb"))),
  ...(external?files.map(name=>read(name+".bin")):[])
]);
const api = wasm.instance.exports;
api.__wasm_call_ctors?.();
const banks = Array.from($("model").options).map(()=>[]);
let rows, duration, raf, start, nodes, scale, cx, cy;
const model = () => $("model").selectedIndex;
const frame = () => Number($("frame").value);

// Only copied results survive an export. Memory can grow during either call.
function buffer(bytes,fn) {
  const ptr = api.blood_alloc(bytes,16) >>> 0;
  if (!ptr) throw Error("Allocation failed");
  try { return fn(ptr); } finally { api.blood_free(ptr,bytes); }
}
const programs=[blend,ease];
let selected=0;
const rigIndex=()=>Math.min(2,model());
const parse=program=>JSON.parse(new TextDecoder().decode(program));
const names=files.map((_,i)=>{
  const source=clips[i];
  const json=external?source:source.slice(20,20+new DataView(source).getUint32(12,true));
  return parse(json).nodes.map((node,index)=>index+" · "+(node.name||"Unnamed"));
});
let active, weights=null;
function syncMask() {
  const node=Number($("node").value);
  const row=Number($("row").value);
  const rules=active.schema===2?active.rules.filter(r=>r.row===row):[];
  const lookup=new Map(rules.map(r=>[r.node,r.weight]));
  weights=active.schema===2?Array.from({length:nodes},(_,i)=>{
    while(i>=0&&!lookup.has(i)) i=rows[i*4+3];
    return lookup.get(i)??0;
  }):null;
  $("influence").value=weights?Math.round(100*weights[node]):100;
  $("strength").value=Number($("influence").value)+"%";
  $("inherit").disabled=!lookup.has(node);
  $("ruleCount").textContent=weights?rules.length+" overrides · "+(lookup.has(node)?"explicit":"inherited"):"Whole pose";
  for (let i=0;i<nodes;i++) {
    $("node").options[i].textContent=names[rigIndex()][i]+(lookup.has(i)?" *":"");
  }
}
function syncEditor(doc) {
  active=doc;
  const n=$("node"), row=$("row");
  if(n.dataset.rig!==String(rigIndex())) {
    n.dataset.rig=rigIndex();
    n.replaceChildren(...names[rigIndex()].map((name,i)=>new Option(name,i)));
    n.value=rigIndex()===2?"15":"4";
  }
  const count=1+Math.max(0,...doc.ops.map(op=>op.mask??0));
  const old=Number(row.value);
  row.replaceChildren(...Array.from({length:count},(_,i)=>new Option("Row "+i,i)));
  row.value=Math.min(old,count-1);
  syncMask();
}
function install(data) {
  pause();
  sample(data);
  programs[2]=data;
  $("graph").options[2]=new Option("Custom");
  $("graph").selectedIndex=selected=2;
}
function setRule(remove) {
  const doc=structuredClone(active), node=Number($("node").value), row=Number($("row").value);
  if(doc.schema===1) {
    doc.schema=2;
    doc.rig=rigIndex();
    doc.rules=[];
    doc.ops.at(-1).mask=0;
  }
  doc.rules=doc.rules.filter(r=>r.node!==node||r.row!==row);
  if(!remove) doc.rules.push({row,node,weight:Number($("influence").value)/100});
  try {
    install(new TextEncoder().encode(JSON.stringify(doc)).buffer);
    $("message").textContent="Compiled local mask";
  } catch {
    $("message").textContent="Mask rejected · previous graph retained";
  }
}
$("row").onchange=$("node").onchange=()=>{syncMask();draw();};
$("influence").oninput=()=>{$("strength").value=$("influence").value+"%";};
$("apply").onclick=()=>setRule(false);
$("inherit").onclick=()=>setRule(true);
$("saveGraph").onclick=()=>{
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([programs[selected]],{type:"application/json"}));
  a.download=files[rigIndex()]+"-graph.json";
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};

function sample(program=programs[selected]) {
  const doc=parse(program), ops=doc.ops;
  if(doc.schema===2 && (doc.rig!==rigIndex() || !Array.isArray(doc.rules) ||
      !Array.isArray(ops) || !ops.some(op=>Number.isInteger(op.mask)))) throw Error("Invalid masked graph");
  if(!Array.isArray(ops)) throw Error("Missing graph operations");
  const data = clips[Math.min(2,model())], weight = Number($("weight").value)/100;
  const fox = model()>=2;
  nodes = fox?26:22;
  $("summary").textContent = nodes+" nodes · "+(fox?24:19)+" joints · 61 samples";
  $("credit").textContent = fox ? "Fox · PixelMannen (CC0) · tomkranis, AsoboStudio and scurest (CC BY 4.0) · Adapted projection" :
    "Motion © 2017 Cesium · CC BY 4.0 · Adapted skeleton view";
  buffer(data.byteLength,input=>buffer(61*nodes*4*4,out=>{
    new Uint8Array(api.memory.buffer,input,data.byteLength).set(new Uint8Array(data));
    const next = buffer(program.byteLength,g=>{
      new Uint8Array(api.memory.buffer,g,program.byteLength).set(new Uint8Array(program));
      const run=(p,n)=>api.sample_program(g,program.byteLength,input,data.byteLength,p,n,model(),weight,out,61*nodes*4);
      if(!external) return run(0,0);
      const bin=clips[files.length+Math.min(2,model())];
      return buffer(bin.byteLength,p=>{
        new Uint8Array(api.memory.buffer,p,bin.byteLength).set(new Uint8Array(bin));
        return run(p,bin.byteLength);
      });
    });
    if (!(next>0)) throw Error("Invalid graph");
    duration=next;
    rows = new Float32Array(api.memory.buffer,out,61*nodes*4).slice();
  }));
  const xs=[], ys=[];
  for(let k=0;k<rows.length;k+=4) {
    if (k/4%nodes < (fox?2:3-model())) continue;
    xs.push(.81*rows[k]-.59*rows[k+2]);
    ys.push(rows[k+1]-.11*rows[k+2]);
  }
  const bounds = a=>[Math.min(...a),Math.max(...a)];
  const [x0,x1] = bounds(xs), [y0,y1] = bounds(ys);
  cx=(x0+x1)/2;cy=(y0+y1)/2;
  scale=Math.min(510/(x1-x0),370/(y1-y0));
  syncEditor(doc);
  $("result").textContent="→ Slot "+(1+ops.length);
  $("mix").value = weight.toFixed(2);
  events();
  draw();
}
function edit(erase=64) {
  pause();
  if (erase===64 && (!$("id").value || !$("id").reportValidity())) return;
  const bank = banks[model()];
  buffer(512,ptr=>{
    new Uint32Array(api.memory.buffer,ptr,128).set(bank.flat());
    const n = api.edit_events(ptr,128,bank.length,frame(),Number($("id").value),erase)-1;
    if (n<0) throw Error("Invalid marker");
    const pairs = new Uint32Array(api.memory.buffer,ptr,128);
    banks[model()] = Array.from({length:n},(_,i)=>[pairs[2*i],pairs[2*i+1]]);
  });
  events();
  draw();
}
function events() {
  const bank = banks[model()];
  $("count").textContent = bank.length+" / 64 events";
  $("add").disabled = bank.length===64;
  $("list").replaceChildren();
  bank.forEach(([f,id],i)=>{
    const row = document.createElement("article"), go = document.createElement("button"), del = go.cloneNode();
    go.textContent = "Event "+id+"  ·  "+(duration*f/60).toFixed(3)+" s";
    go.onclick = ()=>{pause(); $("frame").value=f; draw();};
    del.textContent = "Remove";
    del.onclick = ()=>edit(i);
    row.append(go,del);
    $("list").append(row);
  });
}
function draw() {
  const f = frame(), root = model()>=2?2:3-model();
  const point = i=>{
    const k = 4*nodes*f+i*4;
    return [300+scale*(.81*rows[k]-.59*rows[k+2]-cx),245-scale*(rows[k+1]-cy-.11*rows[k+2])];
  };
  ctx.clearRect(0,0,600,500);
  ctx.lineCap="round";
  ctx.lineWidth=1;
  ctx.strokeStyle="#26485a";
  for (let y=20;y<480;y+=40) {
    ctx.beginPath();ctx.moveTo(25,y);ctx.lineTo(575,y);ctx.stroke();
  }
  ctx.strokeStyle="#56dcbc";ctx.lineWidth=6;
  for (let j=root+1;j<nodes;j++) {
    const parent = rows[4*nodes*f+4*j+3];
    if (parent<root) continue;
    if(weights) ctx.strokeStyle=weights[j]===0?"#526678":weights[j]===1?"#56dcbc":"#ffbe68";
    ctx.beginPath();ctx.moveTo(...point(parent));ctx.lineTo(...point(j));ctx.stroke();
  }
  for (let j=root;j<nodes;j++) {
    ctx.fillStyle=weights && j===Number($("node").value)?"#fb7b76":j===root?"#ffbe68":"#d5fcff";
    ctx.beginPath();ctx.arc(...point(j),j===root?7:4,0,2*Math.PI);ctx.fill();
  }
  ctx.fillStyle="#8eb1bd";ctx.font="14px system-ui";
  ctx.fillText("WORLD SPACE   /   SAMPLE "+f,24,32);
  ctx.fillStyle="#ffbe68";
  for(const [k] of banks[model()]) ctx.fillRect(25+k*9,459,3,14);
  ctx.fillStyle="#56dcbc";ctx.fillRect(25+f*9,476,5,5);
  $("time").value = (f*duration/60).toFixed(3)+" / "+duration.toFixed(3)+" s";
  const ids = banks[model()].filter(([k])=>f===k).map(([,id])=>id);
  $("status").textContent = ids.length ? "At cursor · "+ids.join(", ") : "No events at cursor";
}
function pause() { cancelAnimationFrame(raf);raf=0;$("play").textContent="Play"; }
function tick(now) {
  $("frame").value = Math.min(60,Math.floor((now-start)*60/(duration*1000)));
  draw();
  if(frame()===60) pause(); else raf=requestAnimationFrame(tick);
}
$("play").onclick = ()=>{
  if(raf) return pause();
  start=performance.now()-(frame()%60)*duration*1000/60;
  $("play").textContent="Pause";
  raf=requestAnimationFrame(tick);
};
$("graph").onchange=()=>{
  pause();
  selected=$("graph").selectedIndex;
  $("message").textContent="";
  sample();
};
$("load").onclick=()=>$("file").click();
$("file").onchange=async()=>{
  const file=$("file").files[0];
  $("file").value="";
  if(!file) return;
  try {
    if(!file.size||file.size>4096) throw Error("Graph size");
    const data=await file.arrayBuffer();
    install(data);
    $("message").textContent="Loaded local graph";
  } catch {
    $("message").textContent="Invalid graph · previous graph retained";
  }
};
$("weight").onchange=()=>{pause();sample();};
$("model").onchange=()=>{
  pause();
  if(programs[2]) {
    const doc=parse(programs[2]);
    const mismatch=doc.schema===2&&doc.rig!==rigIndex();
    $("graph").options[2].disabled=mismatch;
    if(mismatch && selected===2) {
      $("graph").selectedIndex=selected=0;
      $("message").textContent="Custom mask belongs to another rig";
    }
  }
  sample();
};
$("frame").oninput = ()=>{pause();draw();};
$("add").onclick = ()=>edit();
$("export").onclick = ()=>{
  const markers = banks[model()].map(([f,id])=>({time:duration*f/60,id}));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(markers,null,2)],{type:"application/json"}));
  a.download = $("model").value+"-markers.json";
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
window.addEventListener("pagehide",pause);
sample();

// Expose the high-water capacity for the repeat-load check, never a live view.
export function memoryBytes() { return api.memory.buffer.byteLength; }
export function snapshot() { return rows.slice(); }
