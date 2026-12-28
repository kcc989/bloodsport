import {mount} from "./app.js";
import {openStream} from "./output.mjs";

// A view owns its context. Never suspend a shared audio graph from one view.
export function cooperate(api,canvas,config,notify,open=openStream) {
  const view=mount(api,canvas,config);
  const {signal}=view;
  let audio,stream,frame=null,epoch=0n,last=-1n,ticket=0,frames=0;
  let pending=false,status="paused",reason="";
  view.pauseInput();
  const state=()=>({...view.state(),status,reason,pending,frames,last,
    queued:frame!==null,audio:audio?.state,stream:!!stream});
  function pause(why="manual") {
    if(signal.aborted || status==="paused") return;
    ticket++;
    status="paused";
    reason=why;
    view.pauseInput();
    if(frame!==null) cancelAnimationFrame(frame);
    frame=null;
    stream?.close();
    stream=null;
    if(audio && audio.state!=="closed") {
      const id=ticket;
      audio.suspend().catch(error=>{
        if(id===ticket && !signal.aborted) {reason=error.message; notify(state())}
      });
    }
    notify(state());
  }
  function schedule(id) {
    const draw=view.frame();
    frame=requestAnimationFrame(()=>{
      if(id!==ticket || signal.aborted) return;
      frame=null;
      if(view.suspended()) return pause("background");
      if(view.state().full) return pause("Input log full");
      const beat=view.beat(epoch);
      if(beat!==last && draw()) {
        frames++;
        last=beat;
        notify(state());
      }
      if(ticket===id && !signal.aborted) schedule(id);
    });
  }
  async function resume(withAudio=false) {
    if(pending || status!=="paused" || view.suspended()) return false;
    const id=++ticket;
    pending=true;
    status="starting";
    reason="";
    try {
      if(withAudio) {
        audio??=new AudioContext();
        await audio.resume();
        if(id!==ticket) return false;
        const next=await open(audio,1024);
        if(id!==ticket) { next.close(); return false; }
        stream=next;
        // Silent block exercises handoff without playing a sound.
        if(!stream.push(new Float32Array(2048)) || !stream.start(audio.currentTime))
          throw Error("Audio queue unavailable");
      }
      if(!view.resumeInput()) throw Error("Background");
      epoch=view.now();
      last=-1n;
      status="running";
      schedule(id);
      return true;
    } catch(error) {
      if(id===ticket) pause(error.message);
      return false;
    } finally {
      pending=false;
      if(!signal.aborted) notify(state());
    }
  }
  document.addEventListener("visibilitychange",()=>{if(document.hidden) pause("hidden")},{signal});
  document.addEventListener("freeze",()=>pause("freeze"),{signal});
  window.addEventListener("pagehide",()=>pause("pagehide"),{signal});
  window.addEventListener("blur",()=>pause("window blur"),{signal});
  // Canvas focus handoff releases input via the host. Both views may still draw.
  return {state,pause,resume,close(){
    if(signal.aborted) return;
    pause("closed");
    view.close();
    return audio?.close();
  }};
}
