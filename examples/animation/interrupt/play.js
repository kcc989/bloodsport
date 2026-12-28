const check = ok => { if (!ok) throw Error("Playback verification failed"); };
const {instance:{exports:app}} = await WebAssembly.instantiateStreaming(fetch("fades.wasm"));
app.__wasm_call_ctors?.();
const read = async name => (await fetch(name)).arrayBuffer();
const project=new URLSearchParams(location.search).has("project");
const human=new URLSearchParams(location.search).has("human");
const raw = await read(human?"Knight.glb":"Fox.glb");
const data = app.blood_alloc(raw.byteLength,16)>>>0;
const result = app.blood_alloc(271*4,16)>>>0;
const mesh = app.blood_alloc(5184*4,16)>>>0;
const input = app.blood_alloc(880,16)>>>0;
check(data && result && mesh && input);
new Uint8Array(app.memory.buffer,data,raw.byteLength).set(new Uint8Array(raw));
function open() {
  const key = (human?app.open_human:app.open_player)(data,raw.byteLength);
  check(key);
  return key;
}
function solverOf(mode) {
  return [0,1,2,2,3,4,3,4,5,5,4,5,6,6,6,6,6,6][mode];
}
function widthOf(mode) {
  return [82,82,82,89,91,91,91,91,94,94,265,265,100,100,271,100,100,271][mode];
}
function step(key,tick,clip,mode,draw,frames) {
  if (frames) new Float32Array(app.memory.buffer,input,frames.length).set(frames);
  const solver=solverOf(mode);
  check(app.step_player(key,tick,clip,solver,3,input,frames?frames.length:0,result,widthOf(mode),mesh,draw && !human?5184:0));
}
const points = () => new Float32Array(app.memory.buffer,mesh,5184);
window.verify = async () => {
  const sequence = await (await fetch("sequence.json")).json();
  const report = [];
  const supports = new Float32Array(await read("supports.bin"));
  const alternating = new Float32Array(await read("alternating.bin"));
  const person=human?new Float32Array(await read("human.bin")):null;
  for (const mode of human?[10,11,14,17]:[0,1,2,3,4,5,6,7,8,9,12,13,15,16]) {
    const stride=mode>=15?20:10;
    const frames=mode>=15?new Float32Array(await read("forecast"+mode+".bin")):
      human?person:[6,7,9,13].includes(mode)?alternating:supports;
    const width = widthOf(mode);
    const rows = new Float32Array(await read("trace"+mode+".bin"));
    const ref = human?null:new Float32Array(await read("mesh"+mode+".bin"));
    const key = open();
    const size = app.memory.buffer.byteLength;
    let peak = 0, warm;
    function compare(actual,expected) {
      for (let j=0;j<actual.length;j++) peak=Math.max(peak,Math.abs(actual[j]-expected[j]));
    }
    const times=[];
    for (let run=0;run<11;run++) {
      const player = run===0?key:open();
      const loaded = app.memory.buffer.byteLength;
      if (run===3) warm=loaded;
      if (run>3) check(loaded===warm);
      const start = performance.now();
      for (let i=0;i<sequence.length;i++) {
        step(player,i+1,sequence[i],mode,run===0 && i===131,mode>=3?frames.subarray(i*stride,(i+1)*stride):null);
        if (run===0) {
          compare(new Float32Array(app.memory.buffer,result,width),rows.subarray(i*width,i*width+width));
          if (!human && i===131) compare(points(),ref);
        }
      }
      if (run) times.push((performance.now()-start)*1000/sequence.length);
      check(app.memory.buffer.byteLength===loaded);
      app.close_player(player);
      check(!app.step_player(player,1,0,solverOf(mode),3,input,mode>=3?stride:0,result,width,mesh,0));
    }
    check(peak<0.001);
    report.push({mode,peak,loadGrowth:warm-size,us:times.sort((a,b)=>a-b)[5]});
  }
  let peak=0;
  for (const clip of [1,2]) for (const solve of [0,1,2]) {
    const switches=[];
    const baseline=new Float32Array(await read("descent"+Number(human)+clip+solve+".bin"));
    const mode=human?(solve?17:10):(solve?15:5);
    const size=human?271:100;
    for (let height=0;height<=16;height+=2) {
      const key=open();
      for (let i=0;i<110;i++) {
        const frames=descent(i-80,height,solve===2);
        const start=performance.now();
        step(key,i+1,i<80?0:clip,mode,false,solve?frames:frames.slice(0,10));
        if (i===80) switches.push((performance.now()-start)*1000);
        const actual=new Float32Array(app.memory.buffer,result,widthOf(mode));
        for (let j=0;j<actual.length;j++) peak=Math.max(peak,Math.abs(actual[j]-baseline[(height*55+i)*size+j]));
      }
      app.close_player(key);
    }
    switches.sort((a,b)=>a-b);
    report.push({clip,solve,median:switches[4],max:switches[8]});
  }
  check(peak<0.001);
  report.push({descentPeak:peak});
  return report;
};

function skeleton(canvas) {
  const ctx=canvas.getContext("2d");
  const edges=[[30,21,20,18],[20,9,8,7,6],[20,16,15,14,13],[30,25,24,23,22],[30,29,28,27,26]];
  return (j,row)=>{
    const x=i=>360+720*j+235*(row[94+3*i]*.73+row[96+3*i]*.68);
    const y=i=>395-235*row[95+3*i];
    ctx.clearRect(j*720,0,720,434);
    ctx.strokeStyle="#637483";
    ctx.lineWidth=2;
    ctx.beginPath(); ctx.moveTo(j*720+50,395); ctx.lineTo(j*720+670,395); ctx.stroke();
    ctx.lineCap="round"; ctx.lineJoin="round";
    for (const [index,path] of edges.entries()) {
      ctx.strokeStyle=["#f6eee2","#73b4b0","#e4a153","#73b4b0","#e4a153"][index];
      ctx.lineWidth=index?16:30;
      ctx.beginPath();
      for (const i of path) ctx.lineTo(x(i),y(i));
      ctx.stroke();
      ctx.fillStyle="#f6eee2";
      for (const i of path) {
        ctx.beginPath(); ctx.arc(x(i),y(i),index?5:10,0,2*Math.PI); ctx.fill();
      }
    }
    ctx.beginPath(); ctx.arc(x(18),y(18)-26,32,0,2*Math.PI); ctx.fill();
  };
}
const canvas = document.querySelector("canvas");
async function fox(canvas) {
// Fixed fixture has one unindexed primitive and one embedded PNG.
const end = 20+new DataView(raw).getUint32(12,true);
const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(raw,20,end-20)));
const uv = doc.accessors[doc.meshes[0].primitives[0].attributes.TEXCOORD_0];
const image = doc.bufferViews[doc.images[0].bufferView];
const offset = end+8+image.byteOffset;
const texture = await createImageBitmap(new Blob([raw.slice(offset,offset+image.byteLength)],{type:"image/png"}));

const gl = canvas.getContext("webgl2",{antialias:true});
const program = gl.createProgram();
function shader(type,source) {
  const s=gl.createShader(type);
  gl.shaderSource(s,source);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
  gl.attachShader(program,s);
}
shader(gl.VERTEX_SHADER,`#version 300 es
layout(location=0) in vec3 p;
layout(location=1) in vec2 uv;
out vec2 tex;
void main(){
  tex=uv;
  gl_Position=vec4((p.z+8.+p.x*.22)/100.,(p.y-${project?"36.":"44."})/60.,(-p.x+p.z*.22)/90.,1.);
}`);
shader(gl.FRAGMENT_SHADER,`#version 300 es
precision mediump float;
uniform sampler2D base;
in vec2 tex;
out vec4 color;
void main(){color=texture(base,tex);}`);
gl.linkProgram(program);
check(gl.getProgramParameter(program,gl.LINK_STATUS));
gl.useProgram(program);
gl.enable(gl.DEPTH_TEST);
gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,texture);
gl.generateMipmap(gl.TEXTURE_2D);
texture.close();
gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(raw,end+8+doc.bufferViews[uv.bufferView].byteOffset,3456),gl.STATIC_DRAW);
gl.enableVertexAttribArray(1);
gl.vertexAttribPointer(1,2,gl.FLOAT,false,0,0);
gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
gl.bufferData(gl.ARRAY_BUFFER,5184*4,gl.DYNAMIC_DRAW);
gl.enableVertexAttribArray(0);
gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);
  return (j,row,frames)=>{
    if (!j) {
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      if (project) {
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(0,Math.round((24+frames[1])*434/120),1440,2);
        gl.clearColor(.38,.7,.68,1);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.clearColor(0,0,0,0);
        gl.disable(gl.SCISSOR_TEST);
      }
    }
    gl.viewport(j*720,0,720,434);
    gl.bufferSubData(gl.ARRAY_BUFFER,0,points());
    gl.drawArrays(gl.TRIANGLES,0,1728);
  };
}
const render=human?skeleton(canvas):await fox(canvas);
const players=[open(),open()];
const limits=project || human || new URLSearchParams(location.search).has("limits");
const match=limits || new URLSearchParams(location.search).has("phase");
const feet=match || new URLSearchParams(location.search).has("feet");
const inputs=document.querySelectorAll("input");
const status=document.querySelector("aside");
let phase=0, verdict="";
if (feet) {
  document.querySelector("h1").textContent="Hold a moving support";
  document.querySelector("section").innerHTML="<b>Velocity carry</b><b>Same fade + hind foot targets</b>";
  document.querySelector("fieldset").hidden=false;
  document.querySelector("a").href="./";
  document.querySelector("a").textContent="Compare against cuts";
}
if (match) {
  document.querySelector("h1").textContent="Choose the incoming phase";
  document.querySelector("section").innerHTML="<b>Restart at zero</b><b>Match support windows</b>";
  document.querySelector("p").textContent="Walk at half speed. Run at full speed. Both sides use the same moving supports and fade duration.";
  document.querySelectorAll("a")[1].hidden=true;
}
if (limits) {
  document.querySelector("h1").textContent=human?"Compare humanoid transitions":"Limit projected foot motion";
  document.querySelector("section").innerHTML="<b>Phase match</b><b>Phase match + motion limits</b>";
  document.querySelectorAll("a")[2].hidden=true;
  if (human) {
    document.querySelectorAll("button")[1].textContent="Idle";
    inputs[0].parentElement.lastChild.textContent=" Alternate foot targets";
    document.querySelector("p").textContent="Joint projection · Walk at half speed and Run at full speed. Alternate targets every 60 ticks.";
    document.querySelectorAll("small")[1].textContent="KayKit Adventurers · Knight by Kay Lousberg (CC0) · projected joint origins";
  }
}
function descent(age,height,dense=false) {
  const frames=[];
  for (const ahead of dense?Array.from({length:20},(_,i)=>i):[0,19]) {
    const amount=Math.min(1,Math.max(0,(age+ahead)/19))*height;
    const dy=amount*(human ? .01 : 1)*(dense ? .5 : 1);
    const y=(human ? .045 : 0)-dy;
    const x=human ? .07 : 0;
    frames.push(x,y,0,0,1,-x,y,0,0,1);
    if (dense) frames.push(dy);
  }
  return frames;
}
let change=null;
if (project) {
  document.querySelector("h1").textContent="Anticipate a lowering platform";
  document.querySelector("section").innerHTML="<b>Phase match</b><b>Projected contacts</b>";
  document.querySelector("fieldset").innerHTML='<label>Drop on switch <input type="range" min="0" max="16" step="2" value="10"><span>10</span></label> <label><input id="dense" type="checkbox" checked> All 20 samples</label>';
  document.querySelector("fieldset").append(status);
  const slider=document.querySelector("fieldset input");
  slider.oninput=()=>document.querySelector("fieldset span").textContent=slider.value;
  document.querySelector("p").textContent="Start with Run. Pause and reload to compare another drop. Both feet follow a 19-tick descent.";
  document.querySelectorAll("a")[3].hidden=true;
}
function support(t) {
  if (project) return descent(change?t-change.tick:-20,change?.height??0,document.querySelector("#dense").checked);
  if (human) {
    phase=Math.max(0,Math.min(10,phase+(inputs[0].checked?1:-1)));
    const u=Math.min(phase/10,(t%60)/10,(60-t%60)/10);
    const w=u*u*(3-2*u), left=Math.floor(t/60)%2===0;
    return [.07,.045+.015*Math.sin(t*.018),.02*Math.cos(t*.023),.04*Math.sin(t*.014),left?w:0,
      -.07,.045+.015*Math.sin(t*.018+1),.02*Math.cos(t*.023+1)-(inputs[1].checked ? .5 : 0),.04*Math.sin(t*.014+1),left?0:w];
  }
  phase=Math.max(0,Math.min(12,phase+(inputs[0].checked?1:-1)));
  const u=phase/12, w=u*u*(3-2*u);
  return [0,1.5*Math.sin(t*.018),2*Math.cos(t*.023),.04*Math.sin(t*.014),w,
          0,1.5*Math.sin(t*.018+1),2*Math.cos(t*.023+1)-(inputs[1].checked?50:0),.04*Math.sin(t*.014+1),w];
}
const controls = [...document.querySelectorAll("button")];
const label = document.querySelector("output");
let tick=0, clip=0, paused=false, last=performance.now(), due=1;
function choose(i) {
  if (project && i!==clip && !change) {
    change={tick:tick+1,height:Number(document.querySelector("fieldset input").value)};
    for (const input of document.querySelectorAll("fieldset input")) input.disabled=true;
  }
  clip=i; verdict="";
  controls.slice(1).forEach((b,j)=>b.setAttribute("aria-pressed",i===j));
}
choose(0);
controls.slice(1).forEach((b,i)=>b.onclick=()=>choose(i));
controls[0].onclick=()=>{
  paused=!paused;
  controls[0].textContent=paused?"Play":"Pause";
};
function animate(now) {
  if (!paused) due+=Math.min(12,(now-last)*0.12);
  last=now;
  while (due>=1) {
    due--;
    tick++;
    const draw=due<1;
    const pair=feet?support(tick):null;
    let metrics="";
    for (let j=0;j<2;j++) {
      const frames=project && !j?pair.slice(0,10):match || j===1?pair:null;
      if (project && !j && pair.length===220) {
        frames[1]-=pair[10];
        frames[6]-=pair[10];
      }
      const mode=project?(human?(j?17:10):(j?15:5)):human?10+j:limits?(j?8:5):match?4+j:feet?(j?3:2):j*2;
      step(players[j],tick,clip,mode,draw,frames);
      if (limits && j) {
        const flag=new Float32Array(app.memory.buffer,result,94)[91];
        if (flag) {
          verdict=flag<0?"Fallback":flag===2?"Uncertain":"Accepted";
          if (project) verdict+=" · "+new Float32Array(app.memory.buffer,result,widthOf(mode)).at(-6)+" tried";
        }
      }
      if (match && draw) {
        const row=new Float32Array(app.memory.buffer,result,91);
        metrics+=(j?"   |   ":"")+"Start "+row[90]+"/120 s  ·  Drop "+row[82].toFixed(1)+
          "  ·  Errors "+row[84].toFixed(2)+" / "+row[87].toFixed(2);
        if (j) status.textContent=metrics+"  "+verdict;
      } else if (frames && draw) {
        const row=new Float32Array(app.memory.buffer,result,89);
        status.textContent="Weight "+frames[4].toFixed(2)+"   ·   Drop "+row[82].toFixed(2)+
          "   ·   Foot errors "+row[84].toFixed(3)+" / "+row[87].toFixed(3)+
          "   ·   Beyond reach "+row[85].toFixed(2)+" / "+row[88].toFixed(2);
      }
      if (draw) render(j,new Float32Array(app.memory.buffer,result,widthOf(mode)),frames);
    }
    label.textContent="Tick "+tick;
  }
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);
