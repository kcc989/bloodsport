// Test-only sink. Store the rendered PCM and its absolute context frames.
// The diagnostic source never produces a stereo zero except during a gap.
class Capture extends AudioWorkletProcessor {
  constructor({processorOptions:{frames}}){
    super();
    this.samples=new Float32Array(frames*2);
    this.positions=new Float64Array(frames);
    this.at=0;
  }
  process(inputs){
    const [l,r]=inputs[0];
    if(!r)return true;
    for(let i=0;i<l.length;i++){
      if(!l[i] && !r[i])continue;
      this.samples[this.at*2]=l[i];
      this.samples[this.at*2+1]=r[i];
      this.positions[this.at++]=currentFrame+i;
      if(this.at===this.positions.length){
        this.port.postMessage({samples:this.samples,positions:this.positions},
          [this.samples.buffer,this.positions.buffer]);
        return false;
      }
    }
    return true;
  }
}
registerProcessor("control-meter",Capture);
