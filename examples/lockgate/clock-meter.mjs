// Unlike the source-only probe, keep every sample including digital silence.
class ClockMeter extends AudioWorkletProcessor {
  constructor(){
    super();
    this.port.onmessage=({data:{begin,frames}})=>{
      this.begin=begin;
      this.capture=new Float32Array(2*frames);
      this.at=0;
    };
  }
  process(inputs){
    if(!this.capture)return true;
    const [left,right]=inputs[0];
    if(!right)return true;
    for(let i=0;i<left.length;i++){
      const frame=currentFrame+i;
      if(frame<this.begin)continue;
      if(frame!==this.begin+this.at/2){
        this.port.postMessage({error:"Lost context frames"});
        return false;
      }
      this.capture[this.at++]=left[i];
      this.capture[this.at++]=right[i];
      if(this.at===this.capture.length){
        this.port.postMessage({capture:this.capture},[this.capture.buffer]);
        return false;
      }
    }
    return true;
  }
}
registerProcessor("clock-meter",ClockMeter);
