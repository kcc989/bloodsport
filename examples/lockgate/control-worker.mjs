import {bindProducer} from "./output.mjs";

const frames=150*960;
const limit=4;
function check(ok){if(!ok)throw Error("Control producer invariant failed")}

async function play({endpoint}){
  const {create}=await import("./worker/engine.mjs");
  const engine=await create();
  const stream=bindProducer(endpoint);
  const {api,alloc}=engine;
  const input=alloc(960),output=alloc(1920);
  const view=(p,n)=>new Float32Array(api.memory.buffer,p,n);
  const pending=[],committing=[];
  let cursor=0,generation=1;
  let active={x:4,z:5,level:.5};
  function finish(event,status,applied=null){
    postMessage({receipt:{...event,status,applied}});
  }
  function schedule(event){
    if(event.generation!==generation)return finish(event,"stale");
    if(pending.length>=limit)return finish(event,"full");
    const {target,late}=event;
    if(!Number.isSafeInteger(target)||target<0||target>=frames||
       !Number.isFinite(event.x)||!Number.isFinite(event.z)||
       !(event.level>=.5 && event.level<=1)||!["drop","next"].includes(late))return finish(event,"invalid");
    event.cursor=cursor;
    if(cursor>=frames || target<cursor && late==="drop")return finish(event,"dropped");
    const at=Math.max(cursor,target);
    // One click and one spatial change per source sample in this app.
    if(pending.some(p=>p.at===at))return finish(event,"collision");
    pending.push({event,at});
    pending.sort((a,b)=>a.at-b.at);
  }
  try{
    const source=new Float32Array(await (await fetch("scripted.pcm")).arrayBuffer());
    // Cancel both a scheduled block and future commands before restarting.
    check(stream.push(new Float32Array(1920).fill(.5)) && stream.start(3600));
    await new Promise(resolve=>{
      onmessage=({data})=>data.reset?resolve():schedule(data);
      postMessage({ready:true});
    });
    check(pending.length===limit);
    check(await stream.reset() && stream.stats().discarded===960);
    ++generation;
    for(const {event} of pending.splice(0))finish(event,"cancelled");
    onmessage=({data})=>schedule(data);
    postMessage({generation});
    for(;cursor<frames;cursor+=960){
      check(await stream.waitForRoom(endpoint.capacity,960,3000));
      const played=cursor+960-endpoint.capacity;
      if(played>0 && played<=120*960 && played%9600===0){
        check(stream.stats().consumed>=played);
        postMessage({tick:played/960});
      }
      const mono=view(input,960);
      for(let i=0;i<960;i++)mono[i]=source[2*(cursor+i)];
      let pos=cursor;
      while(pos<cursor+960){
        const click=pending[0]?.at===pos;
        if(click){
          active=pending.shift().event;
          committing.push({active,pos});
        }
        const end=Math.min(pending[0]?.at??frames,cursor+960);
        const n=end-pos;
        check(api.lockgate_control_span(active.x,active.z,active.level,click && !active.bus,
          input+4*(pos-cursor),n,output+8*(pos-cursor),2*n));
        if(click && active.bus==="buffered"){
          // This fixture targets frame 137 of a block or a late block start.
          check(n>=3 && api.lockgate_cue(output+8*(pos-cursor),6)>=0);
        }
        pos=end;
      }
      if(!stream.push(view(output,1920),cursor+960===frames))
        throw Error("Rejected control block at "+cursor);
      // Return credits only after all spans in this block were accepted.
      for(const {active:event,pos} of committing)
        finish(event,pos===event.target?"exact":"late",pos);
      committing.length=0;
      if(cursor+960===endpoint.capacity)check(stream.start());
    }
    for(let i=0;i<300 && stream.stats().pending;i++){
      await new Promise(resolve=>setTimeout(resolve,5));
      check(await stream.sync());
    }
    const stats=stream.stats();
    check(!pending.length && stats.consumed===frames && stats.pending===0);
    postMessage({stats});
  }finally{
    engine.close();
    stream.close();
  }
}
onmessage=({data})=>{
  onmessage=null;
  play(data).catch(error=>postMessage({error:error.stack??String(error)}));
};
