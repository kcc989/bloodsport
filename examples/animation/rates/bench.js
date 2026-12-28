const read=async file=>{
  const r=await fetch(file);
  if(!r.ok) throw Error(file);
  return r.arrayBuffer();
};
const check=ok=>{if(!ok) throw Error("Playback check failed");};

export async function bench() {
  const {instance:{exports:app}}=await WebAssembly.instantiateStreaming(fetch("rates.wasm"));
  app.__wasm_call_ctors?.();
  const owned=[];
  function alloc(size) {
    const p=app.blood_alloc(size,16)>>>0;
    check(p);
    owned.push([p,size]);
    return p;
  }
  const report={peak:0};
  function compare(row,expected) {
    check(row.length===expected.length);
    for(let i=0;i<row.length;i++) report.peak=Math.max(report.peak,Math.abs(row[i]-expected[i]));
    check(report.peak<1e-5);
  }
  let key;
  try {
    const glb=await read("frames.glb"), data=alloc(glb.byteLength);
    new Uint8Array(app.memory.buffer,data,glb.byteLength).set(new Uint8Array(glb));
    const start=performance.now();
    key=app.open_rates(data,glb.byteLength);
    check(key);
    report.open=performance.now()-start;
    app.blood_free(...owned.pop());
    const t=alloc(400*4), s=alloc(200*4), v=alloc(200*502*4), p=alloc(3716*12);
    const size=app.memory.buffer.byteLength;
    const times=new Float32Array(app.memory.buffer,t,400);
    const strides=new Uint32Array(app.memory.buffer,s,200);
    const vertices=new Float32Array(app.memory.buffer,p,3716*3);
    const path=new Float32Array(await read("path.bin"));
    for(const stride of [0,1,2,4]) {
      strides[0]=stride;
      const ref=new Float32Array(await read("pose-"+stride+".bin"));
      for(let i=0;i<=96;i++) {
        times.set(path.subarray(i*2,i*2+2));
        check(app.step_rates(key,t,2,s,1,v,502,p,vertices.length));
        if(i%7===0) {
          const offset=i/7*vertices.length;
          compare(vertices,ref.subarray(offset,offset+vertices.length));
        }
      }
    }
    for(const n of [50,200]) {
      const bank=new Float32Array(await read("times-"+n+".bin"));
      const costs=[[],[],[]];
      const row=new Float32Array(app.memory.buffer,v,n*502);
      const timeline=new Float32Array(n*10);
      const refs=await Promise.all([0,1,2].map(async m=>new Float32Array(await read("result-"+n+"-"+m+".bin"))));
      for(let f=0;f<110;f++) {
        times.set(bank.subarray(f*2*n,(f+1)*2*n));
        for(let k=0;k<3;k++) {
          const mode=(f+k)%3;
          for(let i=0;i<n;i++) strides[i]=mode===0?0:mode===1?2:[0,1,2,4][i%4];
          const begin=performance.now();
          const ok=app.step_rates(key,t,2*n,s,n,v,n*502,0,0);
          const elapsed=performance.now()-begin;
          check(ok);
          if(f>=10) costs[mode].push(elapsed);
          if(f===109) compare(row,refs[mode]);
          for(let i=0;i<n;i++) for(let j=0;j<10;j++) {
            const x=row[i*502+492+j];
            if(k===0) timeline[10*i+j]=x;
            else check(x===timeline[10*i+j]);
          }
        }
      }
      report[n]=costs.map(a=>{
        a.sort((x,y)=>x-y);
        return [50,94,98].map(i=>+a[i].toFixed(4));
      });
    }
    report.bytes=size;
    check(app.memory.buffer.byteLength===size);
    return report;
  } finally {
    if(key) app.close_rates(key);
    for(const pair of owned) app.blood_free(...pair);
  }
}
