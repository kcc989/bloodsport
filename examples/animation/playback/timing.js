// Test-only instrumentation on this page's private device. Preserve the SDK's
// submit order. Resolve timestamps after timing queue completion.
export function instrument(device) {
  const querySet=device.createQuerySet({type:"timestamp",count:4});
  const resolve=device.createBuffer({size:32,usage:GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC});
  const mapped=device.createBuffer({size:32,usage:GPUBufferUsage.MAP_READ|GPUBufferUsage.COPY_DST});
  const encoder=device.createCommandEncoder.bind(device);
  const write=device.queue.writeBuffer.bind(device.queue);
  let bytes=0,upload=0,passes=0;
  device.queue.writeBuffer=(...args)=>{
    const start=performance.now();
    write(...args);
    upload+=performance.now()-start;
    bytes+=args[2].byteLength;
  };
  device.createCommandEncoder=(...args)=>{
    const e=encoder(...args);
    for(const [method,index] of [["beginComputePass",0],["beginRenderPass",2]]) {
      const begin=e[method].bind(e);
      e[method]=(descriptor={})=>{
        passes++;
        return begin({...descriptor,timestampWrites:{querySet,beginningOfPassWriteIndex:index,endOfPassWriteIndex:index+1}});
      };
    }
    return e;
  };
  return {
    reset(){bytes=upload=passes=0;},
    async read(expected,cpu=false) {
      if(bytes!==expected||passes!==(cpu?1:2)) throw Error("Unexpected submission");
      const e=encoder();
      e.resolveQuerySet(querySet,0,4,resolve,0);
      e.copyBufferToBuffer(resolve,0,mapped,0,32);
      device.queue.submit([e.finish()]);
      await mapped.mapAsync(GPUMapMode.READ);
      const t=new BigUint64Array(mapped.getMappedRange());
      const compute=cpu?0:Number(t[1]-t[0])/1e6,render=Number(t[3]-t[2])/1e6;
      mapped.unmap();
      if(compute<0||render<0) throw Error("Timestamp order");
      return {bytes,upload,compute,render};
    },
    close() {
      device.createCommandEncoder=encoder;
      device.queue.writeBuffer=write;
      querySet.destroy();resolve.destroy();mapped.destroy();
    }
  };
}
