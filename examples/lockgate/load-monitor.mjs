// Test sink only. Verify delivered PCM on the rendering thread without
// forwarding the diagnostic signal to the output device.
class Monitor extends AudioWorkletProcessor {
  constructor({processorOptions:{pcm}}){
    super();
    this.pcm=pcm;
    this.index=0;
    this.silence=0;
    // One gap can begin at each 960-frame submission boundary.
    this.gapFrames=new Uint32Array(150);
    this.began=-1;
    this.first=null;
    this.last=null;
    this.starved=false;
  }
  process(inputs){
    const [left,right]=inputs[0];
    if(!right)return true;
    for(let i=0;i<right.length;i++){
      if(!right[i] && !left[i]){
        if(this.index){
          if(!this.starved){
            this.first??=this.index/2;
            this.last=this.index/2;
            this.starved=true;
          }
          if(this.index%1920){
            this.port.postMessage({error:"Silence inside a submitted block"});
            return false;
          }
          this.gapFrames[this.index/1920]++;
          this.silence++;
        }
        continue;
      }
      this.starved=false;
      if(left[i]!==this.pcm[this.index] || right[i]!==this.pcm[this.index+1]){
        this.port.postMessage({error:"Unexpected PCM at frame "+this.index/2});
        return false;
      }
      if(!this.index)this.began=currentFrame+i;
      this.index+=2;
      if(this.index===this.pcm.length){
        this.port.postMessage({began:this.began,frames:this.index/2,silence:this.silence,gapFrames:this.gapFrames,first:this.first,last:this.last});
        return false;
      }
    }
    return true;
  }
}
registerProcessor("lockgate-monitor",Monitor);
