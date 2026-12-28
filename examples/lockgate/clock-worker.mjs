import {bindProducer} from "./output.mjs";

const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function check(ok){if(!ok)throw Error("Clock producer invariant failed")}

async function pump(endpoint){
  const stream=bindProducer(endpoint);
  const frames=endpoint.capacity;
  const stereo=new Float32Array(await (await fetch("scripted.pcm")).arrayBuffer());
  const block=new Float32Array(2*frames);
  function fill(offset){
    for(let i=0;i<frames;i++){
      block[2*i]=stereo[2*(i+offset)]*.25;
      block[2*i+1]=(offset+i+1)/1048576;
    }
    check(stream.push(block,offset>0));
  }
  fill(0);
  check(await stream.sync());
  const {start,hold}=await new Promise(resolve=>{
    onmessage=({data})=>resolve(data);
    postMessage({ready:true});
  });
  check(stream.start(start/48000));
  check(await stream.waitForRoom(frames,frames,3000));
  // Deliberately withhold the entire second half after the first drains.
  await sleep(hold);
  fill(frames);
  for(let i=0;i<300 && stream.stats().pending;i++){
    await sleep(5);
    check(await stream.sync());
  }
  const stats=stream.stats();
  check(stats.consumed===2*frames && !stats.pending && stream.health().resumed===1);
  // Keep the producer alive until the caller finishes the context tail.
  postMessage({stats});
}
onmessage=({data})=>{
  onmessage=null;
  pump(data).catch(e=>postMessage({error:String(e)}));
};
