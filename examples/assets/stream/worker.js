import {decodeFiles,instantiate} from "./decode.js";

// A single private, single-threaded instance. The owner retires this worker
// after any failure or cancellation, or when its retention limit is reached.
let instance, run = 0;
self.onmessage = async ({data:{id,module,files}}) => {
  try {
    instance ??= await instantiate(module);
    const output = await decodeFiles(instance,files,true,false,phase => postMessage({id,phase}));
    output.run = ++run;
    postMessage({id,output},output.buffers);
  } catch (error) {
    postMessage({id,error:String(error)});
  }
};
