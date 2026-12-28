// Synthetic browser input. Read no physical devices and no application data.
async () => {
  const {attach,eventQueue,Kind} = await import("./host.js");
  const {instance:{exports:api}} = await WebAssembly.instantiateStreaming(fetch("./view.wasm"));
  const canvas = document.createElement("canvas");
  canvas.tabIndex = 0;
  canvas.style.cssText = "position:fixed;left:0;top:0;zoom:2";
  document.body.append(canvas);
  const queue = eventQueue(512);
  const rows = [];
  const ptr = api.blood_alloc(28,16) >>> 0;
  function take() {
    const {kind,position:{x,y,width,height}} = queue.take();
    const row = [x,y,width,height];
    new Int32Array(api.memory.buffer,ptr,4).set(row);
    if (!api.bs_view_delay(ptr,4,ptr+16,3)) throw Error("Bad sample");
    rows.push([kind,...row,...new Int32Array(api.memory.buffer,ptr+16,3)]);
  }
  let blurred = false;
  const stop = attach(canvas,event=>{
    // Force synchronous layout changes between dispatch and the first down.
    if (event.kind === Kind.Focus) Object.assign(canvas.style,{width:"220px",zoom:"1"});
    if (event.kind === Kind.Blur) blurred = true;
    if (!event.position) return;
    if (queue.offer(event) === "full") {
      take();
      if (queue.offer(event) !== "accepted") throw Error("Retry failed");
    }
  },{width:400,height:300},{positions:true});
  function point(type,x,y,touch=false) {
    canvas.dispatchEvent(new PointerEvent("pointer"+type,{
      // Motion changes no button. Keep primary held until pointerup.
      clientX:x,clientY:y,button:type==="move"?-1:0,buttons:type==="up"?0:1,
      pointerType:touch?"touch":"mouse",pointerId:touch?7:1
    }));
  }
  try {
    point("down",320,300);
    if (canvas.clientWidth!==220) throw Error("Expected focus resize");
    Object.assign(canvas.style,{width:"400px",zoom:"2"});
    point("down",400,300,true);
    for (let i=0;i<510;i++) point("move",2*(i%400),300);
    Object.assign(canvas.style,{width:"800px",height:"600px",zoom:"1"});
    point("up",400,300,true);
    point("up",600,300);
    canvas.blur();
    const p = queue.pressure();
    if (!blurred || p.highWater!==512 || p.fullAttempts!==2 || p.pending!==512)
      throw Error(`Unexpected pressure ${JSON.stringify(p)}, blurred=${blurred}`);
    while (queue.pressure().pending) take();
    return rows;
  } finally {
    stop();
    canvas.remove();
    api.blood_free(ptr,28);
  }
}
