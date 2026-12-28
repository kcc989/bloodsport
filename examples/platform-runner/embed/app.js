import {attach,Kind} from "./host.js";

// Each instance owns a Pulse log. Canvas dimensions and the GL context stay
// with the embedder. The mount signal also scopes application listeners.
export function mountInput(api,canvas,config) {
  if(!/^[A-Z][1-9]$/.test(config)) throw Error("Expected a Pulse profile");
  const capacity=8208, size=16+capacity+16;
  const ptr=api.blood_alloc(size,16)>>>0;
  if(!ptr) throw Error("Pulse allocation failed");
  const log=ptr+16, out=log+capacity;
  let paused=false, host, used=0, presses=0, held=false;
  try {
    new Uint8Array(api.memory.buffer,ptr,2).set(new TextEncoder().encode(config));
    const key=api.pulse_key(ptr,2);
    used=api.pulse_begin(log,capacity);
    const receive=({kind,a,t_ns})=>{
      if(paused || !used || ![Kind.Down,Kind.Up,Kind.Focus,Kind.Blur].includes(kind)) return;
      if((kind===Kind.Down || kind===Kind.Up) && key!==a) return;
      used=api.pulse_append(log,capacity,ptr,2,kind,a,t_ns);
      if(!used) { held=false; return; }
      if(api.pulse_score(ptr,2,log,used,0,out,3)!==1) throw Error("Invalid input");
      const state=new Uint32Array(api.memory.buffer,out,3);
      presses=state[0]; held=!!state[2];
    };
    host=attach(canvas,receive,null,{manageSize:false});
    return {
      signal:host.signal,
      state:()=>({presses,held,full:!used,paused}),
      suspended:host.suspended,
      now:host.nowNs,
      beat:start=>host.signal.aborted ? 0n : api.pulse_beat(ptr,2,start,host.nowNs()),
      pauseInput(){
        if(paused || host.signal.aborted) return;
        if(held) receive({kind:Kind.Blur,a:0,t_ns:host.nowNs()});
        paused=true;
      },
      resumeInput(){
        if(host.suspended()) return false;
        if(paused && document.activeElement===canvas && document.hasFocus()){
          paused=false;
          receive({kind:Kind.Focus,a:0,t_ns:host.nowNs()});
        }
        paused=false;
        return true;
      },
      close(){
        if(host.signal.aborted) return;
        host();
        api.blood_free(ptr,size);
      }
    };
  } catch(error) {
    host?.();
    api.blood_free(ptr,size);
    throw error;
  }
}

export function mount(api,canvas,config) {
  const input=mountInput(api,canvas,config);
  const {signal}=input;
  let lost=false, generation=0;
  try {
    const gl=canvas.getContext("webgl",{preserveDrawingBuffer:true});
    if(!gl) throw Error("WebGL unavailable");
    const frame=()=>{
      const ticket=generation;
      return ()=>{
        if(signal.aborted || lost || input.state().paused || ticket!==generation || gl.isContextLost()) return false;
        const {held,presses}=input.state();
        gl.clearColor(held ? 1 : 0,presses%2,0.5,1);
        gl.clear(gl.COLOR_BUFFER_BIT);
        return true;
      };
    };
    canvas.addEventListener("webglcontextlost",event=>{
      event.preventDefault();
      lost=true; generation++;
    },{signal});
    canvas.addEventListener("webglcontextrestored",()=>{
      lost=false; generation++;
      frame()();
    },{signal});
    return {...input,frame,
      pauseInput(){generation++; input.pauseInput()},
      state:()=>({...input.state(),lost,generation})};
  } catch(error) {
    input.close();
    throw error;
  }
}
