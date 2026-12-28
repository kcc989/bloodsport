import {decodeFiles} from "./decode.js";

// The worker owns one single-threaded WASM instance, with no shared linear memory.
self.onmessage = async ({data:{module,files}}) => {
  try {
    const output = await decodeFiles(module,files,true,false,phase => postMessage({phase}));
    postMessage({output},output.buffers);
  } catch (error) {
    postMessage({error:String(error)});
  }
};
