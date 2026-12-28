// One WASM instance per voice. Memory views and DSP state survive callbacks.
class Walk extends AudioWorkletProcessor {
  constructor({processorOptions: p}) {
    super();
    const a=this.api=new WebAssembly.Instance(p.module).exports;
    a.__wasm_call_ctors?.();
    if(sampleRate!==48000)throw Error("Expected 48 kHz");
    this.handle=a.bs_walk_open();
    const alloc=n=>a.blood_alloc(n,16)>>>0;
    this.src=alloc(p.dry.byteLength);
    this.size=p.dry.byteLength/4;
    this.cfg=alloc(36);
    this.meta=alloc(260);
    this.dst=alloc(1024);
    if(!this.handle||!this.src||!this.cfg||!this.meta||!this.dst)throw Error("Mixer initialization failed");
    new Uint8Array(a.memory.buffer,this.src,p.dry.byteLength).set(p.dry);
    this.config=new Float32Array(a.memory.buffer,this.cfg,9);
    this.route=new Float32Array(a.memory.buffer,this.meta,65);
    this.output=new Float32Array(a.memory.buffer,this.dst,256);
    this.at=p.start;
    this.schedule=p.schedule;
    this.next=0;
    this.pending=null;
    this.update(p);
    this.port.onmessage=e=>{this.pending=e.data};
  }
  update(p){
    this.config.set(p.config);
    this.route.set(p.route);
  }
  finish(reason){
    this.api.bs_walk_close(this.handle);
    this.port.postMessage({reason,at:this.at});
    this.port.close();
    return false;
  }
  process(_,outputs){
    const out=outputs[0];
    if(out.length!==2||out[0].length!==128)return this.finish("unsupported quantum");
    if(this.pending){
      if(this.pending.stop)return this.finish("stop");
      this.update(this.pending);
      this.port.postMessage({ack:this.pending.id,at:this.at});
      this.pending=null;
    }
    if(this.schedule && this.next<this.schedule.length && this.schedule[this.next].at===this.at)
      this.update(this.schedule[this.next++]);
    const n=this.api.bs_walk_step(this.handle,this.src,this.size,this.cfg,9,this.meta,65,this.at,this.dst,256);
    if(!n||this.output.byteLength!==1024)return this.finish("invalid block");
    for(let j=0;j<n;j++){
      out[0][j]=this.output[2*j];
      out[1][j]=this.output[2*j+1];
    }
    this.at+=n;
    return this.at*2===this.size?this.finish("end"):true;
  }
}
registerProcessor("soundwalk",Walk);
