// Paused-pose camera scrub. Rebuild when the scene or pose changes.
export async function densePage(device,target,prepare,camera,close) {
  const output=document.querySelector("output"), slider=document.querySelector("input");
  const buttons=[...document.querySelectorAll("button")];
  const scenes=[[50,50],[200,200],[1000,1000],[1000,500]];
  const probe=location.search.includes("probe");
  const timer=probe ? instrument(device) : null;
  let count=50,nearby=50,pose=37,allow=true,cached=false;
  document.querySelector("h2").textContent="KayKit / Camera redraw";
  document.querySelector("main p").textContent="Pan the paused scene. Next pose refreshes the mesh and shadow map.";
  slider.parentElement.hidden=false;
  slider.parentElement.firstChild.textContent="Camera ";
  buttons[4].textContent="Disable reuse";
  for(let i=0;i<4;i++) buttons[i].textContent=i===3?"Mixed 1000":String(scenes[i][0]);
  function reject(fn,kind) {
    try { fn(); } catch (e) { if (e instanceof kind) return; throw e; }
    throw Error("Expected rejection");
  }
  if (probe) reject(()=>target.redraw(camera()),Error);
  async function frame(total,near,x,reuse) {
    timer?.reset();
    const before=performance.now();
    const args=reuse ? null : prepare(total,near,pose);
    const view=camera();
    new DataView(view.buffer,view.byteOffset).setFloat32(48,x,true);
    const ready=performance.now();
    if (reuse) target.redraw(view);
    else target.submit(...args);
    const encoded=performance.now();
    await device.queue.onSubmittedWorkDone();
    const done=performance.now();
    output.textContent=(reuse?"Camera only":"Full update")+" · "+(done-before).toFixed(2)+" ms";
    if (timer) {
      reject(()=>target.redraw(view.subarray(1)),RangeError);
      return timer.read(reuse,ready-before,encoded-ready,done-before);
    }
  }
  async function render() {
    for (const b of [...buttons,slider]) b.disabled=true;
    try {
      await frame(count,nearby,Number(slider.value)*0.24,cached && allow);
      cached=true;
    } catch(e) { output.textContent=e.message; cached=false; }
    finally { for (const b of [...buttons,slider]) b.disabled=false; }
  }
  buttons.forEach((b,i)=>b.onclick=()=>{
    if (i===4) {
      allow=!allow;
      b.textContent=allow?"Disable reuse":"Enable reuse";
    } else {
      if (i===5) pose+=19;
      else [count,nearby]=scenes[i];
      cached=false;
    }
    return render();
  });
  slider.onchange=render;
  window.addEventListener("pagehide",()=>{
    timer?.close();
    close();
    if (probe) reject(()=>target.redraw(new Uint8Array(64)),Error);
  },{once:true});
  if (!probe) await render();
  window.frame=frame;
}

// Test-only instrumentation on a dedicated device. Capture the queue writes
// and each pass separately, resolving timestamps after queue completion.
function instrument(device) {
  const querySet=device.features.has("timestamp-query") ?
    device.createQuerySet({type:"timestamp",count:6}) : null;
  const resolve=querySet && device.createBuffer({size:48,usage:GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC});
  const stage=querySet && device.createBuffer({size:48,usage:GPUBufferUsage.MAP_READ|GPUBufferUsage.COPY_DST});
  const encoder=device.createCommandEncoder.bind(device);
  const write=device.queue.writeBuffer.bind(device.queue);
  let bytes,upload,passes,draws;
  device.queue.writeBuffer=(...args)=>{
    const start=performance.now();
    write(...args);
    upload+=performance.now()-start;
    bytes+=args[2].byteLength;
  };
  device.createCommandEncoder=(...args)=>{
    const e=encoder(...args);
    for(const method of ["beginComputePass","beginRenderPass"]) {
      const begin=e[method].bind(e);
      e[method]=(descriptor={})=>{
        const index=method==="beginComputePass"?0:descriptor.colorAttachments.length?4:2;
        passes.push(index);
        const pass=begin(querySet ? {...descriptor,timestampWrites:{querySet,
          beginningOfPassWriteIndex:index,endOfPassWriteIndex:index+1}} : descriptor);
        if (index) {
          const draw=pass.drawIndexed.bind(pass);
          pass.drawIndexed=(...args)=>{draws++; return draw(...args);};
        }
        return pass;
      };
    }
    return e;
  };
  return {
    reset(){bytes=upload=draws=0; passes=[];},
    async read(reuse,prepare,encode,total) {
      if(passes.join("/")!==(reuse?"4":"0/2/4") || draws!==(reuse?2:3)) throw Error("Unexpected commands");
      const result=[bytes,prepare,upload,encode-upload,total];
      if (!querySet) return result;
      const e=encoder();
      e.resolveQuerySet(querySet,reuse?4:0,reuse?2:6,resolve,0);
      e.copyBufferToBuffer(resolve,0,stage,reuse?32:0,reuse?16:48);
      device.queue.submit([e.finish()]);
      await stage.mapAsync(GPUMapMode.READ);
      const t=new BigUint64Array(stage.getMappedRange());
      for(let i=0;i<6;i+=2) result.push(passes.includes(i) && t[i+1]>t[i]?Number(t[i+1]-t[i])/1e6:-1);
      stage.unmap();
      return result;
    },
    close(){
      device.createCommandEncoder=encoder;
      device.queue.writeBuffer=write;
      querySet?.destroy(); resolve?.destroy(); stage?.destroy();
    }
  };
}
