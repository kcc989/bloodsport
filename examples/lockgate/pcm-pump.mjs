// Same fixed-depth producer on either thread. Replace the block reader
// with a decoder or mixer. Sequence IDs and transient samples are generated
// here, independently of the native reference used by the monitor.
function check(ok){if(!ok)throw Error("Pump invariant failed")}
export async function pump(stream,source,depth,progress){
  const block=new Float32Array(1920);
  block.fill(-.5);
  check(stream.push(block) && stream.start(3600));
  const wait=stream.waitForRoom(960,960,3000);
  const reset=stream.reset();
  check(!await wait && await reset);
  const cancelled=stream.stats();
  check(cancelled.consumed===0 && cancelled.discarded===960 && cancelled.pending===0);
  const base=cancelled.underruns;
  let sum=0;
  for(let i=0;i<150;i++){
    check(await stream.waitForRoom(depth,960,3000));
    for(let j=0;j<960;j++){
      const n=i*960+j;
      const offset=n%28800;
      block[2*j]=offset===15359 || offset===16320 || offset===19200 ? .875 : source[2*n];
      block[2*j+1]=(n+1)/1048576;
    }
    check(stream.push(block,i===149));
    const pending=stream.stats().pending;
    check(pending<=depth);
    sum+=pending;
    if(i+1===depth/960)check(stream.start(0));
    if(i===16 || i>0 && i%24===0 && i<=120)progress(i);
  }
  for(let i=0;i<300 && stream.stats().pending;i++){
    await new Promise(resolve=>setTimeout(resolve,5));
    check(await stream.sync());
  }
  const s=stream.stats();
  check(!s.pending && s.consumed-cancelled.consumed===144000);
  return {meanMs:sum/7200,peakMs:stream.health().peakQueuedMs,missing:s.underruns-base};
}
