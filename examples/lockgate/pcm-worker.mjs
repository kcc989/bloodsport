import {bindProducer} from "./output.mjs";
import {pump} from "./pcm-pump.mjs";
onmessage=async ({data:{endpoint,source}})=>{
  const stream=bindProducer(endpoint);
  try{
    const result=await pump(stream,source,endpoint.capacity,index=>postMessage({index}));
    postMessage({result});
  }catch(error){
    postMessage({error:String(error)});
  }finally{stream.close()}
};
