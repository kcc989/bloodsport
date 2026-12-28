export function showArm(api,data,allocate,buffers) {
  const $=s=>document.querySelector(s);
  $("h1").textContent="Forearm twist";
  $("span").textContent="486 vertices";
  $("small").textContent="Motion © 2017 Cesium · CC BY 4.0 · Retargeted clip   /   Knight by Kay Lousberg · CC0";
  const select=document.createElement("select");
  select.style="font:inherit;color:white;background:#17364a;border:1px solid #477082;border-radius:8px;padding:10px";
  select.add(new Option("Original clip","0"));
  select.add(new Option("Clip + 1.4 rad roll","1.4"));
  select.add(new Option("Turns, reversal and seek","track"));
  $("a").replaceWith(select);
  const count=1782+61*3*1469;
  function sample(roll) {
    const track=roll==="track";
    try {
      const args=data.flatMap(d=>{
        const ptr=allocate(d.byteLength);
        new Uint8Array(api.memory.buffer,ptr,d.byteLength).set(new Uint8Array(d));
        return [ptr,d.byteLength];
      });
      const out=allocate(count*4);
      function run(n) {
        if((track?api.sample_roll(...args,n,out,count):api.sample_twist(...args,n,Number(roll),out,count))!==486) throw Error("Arm rejected");
      }
      run(1);
      if((track||roll==="0") && new URLSearchParams(location.search).has("bench")) {
        const times=[];
        for(let i=0;i<9;i++) {
          const start=performance.now();
          run(1);
          const mid=performance.now();
          run(256);
          times.push(((performance.now()-mid)-(mid-start))*1000/(255*61));
        }
        console.log(track?"Tracking median µs":"Spread and limit median µs",times.sort((a,b)=>a-b)[4]);
      }
      return new Float32Array(api.memory.buffer,out,count).slice();
    } finally {
      while(buffers.length) api.blood_free(...buffers.pop());
    }
  }
  const ctx=$("canvas").getContext("2d");
  const tick=$("#tick");
  const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
  const sub=(a,b)=>a.map((x,i)=>x-b[i]);
  const cross=([x,y,z],[a,b,c])=>[y*c-z*b,z*a-x*c,x*b-y*a];
  function draw() {
    const v=window.arm;
    const track=select.value==="track";
    $("span").textContent=track?"Reset at 52":"486 vertices";
    $("output").value=tick.value;
    const start=1782+Number(tick.value)*3*1469;
    const points=Array.from({length:3},(_,panel)=>Array.from({length:486},(_,i)=>{
      const k=start+panel*1469+11+i*3;
      const [x,y,z]=[v[k],v[k+1],v[k+2]];
      return [.8*x-.6*z,-y,.6*x+.8*z];
    }));
    const all=points.flat(), xs=all.map(p=>p[0]), ys=all.map(p=>p[1]);
    const cx=(Math.min(...xs)+Math.max(...xs))/2,cy=(Math.min(...ys)+Math.max(...ys))/2;
    const scale=Math.min(276/(Math.max(...xs)-Math.min(...xs)),235/(Math.max(...ys)-Math.min(...ys)));
    for(let panel=0;panel<3;panel++) {
      const left=panel*364,k=start+panel*1469;
      ctx.fillStyle="#102633";
      ctx.beginPath();ctx.roundRect(left,0,352,380,15);ctx.fill();
      ctx.fillStyle="#edfaff";ctx.font="600 19px system-ui";
      ctx.fillText((track?["Driver","Stateless","Tracked"]:["Retargeted","Shared roll","Limited then shared"])[panel],left+20,34);
      ctx.fillStyle="#9abcca";ctx.font="14px system-ui";
      ctx.fillText((track?["Added roll reverses at 18","Shortest arc per sample","One previous phase"]:["Single driver","25% arm  ·  50% wrist  ·  25% hand","Swing ≤ 0.15  ·  Roll ±0.10 rad"])[panel],left+20,58);
      const pts=points[panel];
      const faces=[];
      for(let j=0;j<1782;j+=3) {
        const a=pts[v[j]], b=pts[v[j+1]], c=pts[v[j+2]];
        const n=cross(sub(b,a),sub(c,a));
        if(n[2]>=0) continue;
        const light=dot(n,[-.35,.6,-.7])/Math.hypot(...n);
        faces.push({coords:[a,b,c],depth:a[2]+b[2]+c[2],light});
      }
      faces.sort((a,b)=>a.depth-b.depth);
      for(const face of faces) {
        ctx.beginPath();
        for(const [x,y] of face.coords) ctx.lineTo(left+176+(x-cx)*scale,204+(y-cy)*scale);
        ctx.closePath();
        const hue=[201,36,168][panel];
        ctx.fillStyle=ctx.strokeStyle="hsl("+hue+" 63% "+(40+face.light*36)+"%)";
        ctx.lineWidth=.7;ctx.fill();ctx.stroke();
      }
      ctx.fillStyle="#d0eaf4";
      ctx.fillText((track&&panel===2?"Phase  "+v[k].toFixed(3):"Driver roll  "+v[k+1].toFixed(3))+" rad",left+20,355);
    }
  }
  tick.oninput=draw;
  select.onchange=()=>{window.arm=sample(select.value);draw();};
  select.onchange();
}
