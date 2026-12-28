const context=document.querySelector("canvas").getContext("2d");
const colors=["#ef984d","#91d6ba","#9abaf8","#e493ae"];
const circle=(x,z,r,color)=>{
  context.fillStyle=color;context.beginPath();context.arc(x,z,r,0,Math.PI*2);context.fill();
};
context.scale(50,50);
export function paint(trace,frame,ear,direction,opens=285){
  const c=context;
  c.clearRect(0,0,24,10);
  c.fillStyle="#233b43";
  c.fillRect(0,0,14,10);c.fillRect(16,0,8,10);
  c.fillStyle="#537582";c.fillRect(14,4.1,2,1.8);
  c.fillStyle="#101f2a";c.fillRect(5,3,2,4);
  c.fillStyle="#e97154";c.fillRect(10.9,0,.2,frame<opens?10:.4);
  circle(ear,7,.2,"#f2c57c");
  c.fillStyle="#f2c57c";c.fillRect(ear-.03,7,.06,-direction*.65);
  let arrived=0,crossing=0,held=0;
  for(let i=0;i<4;i++){
    const at=(frame*4+i)*5,x=trace[at],z=trace[at+2];
    const stage=trace[at+3];
    if(stage===1)crossing++;
    if(stage===3)arrived++;
    if(trace[at+4])held++;
    c.strokeStyle=colors[i];c.lineWidth=.046;c.beginPath();
    for(let j=Math.max(0,frame-90);j<=frame;j++){
      const p=(4*j+i)*5;c.lineTo(trace[p],trace[p+2]);
    }
    c.stroke();
    circle(22,3.2+i*1.2,.12,colors[i]);
    circle(x,z,.31,trace[at+4]?"#ff5226":"#122b37");
    circle(x,z,.25,colors[i]);
  }
  document.getElementById("status").textContent=(frame/50).toFixed(2)+" s · Gate "+(frame<opens?"closed":"open")+" · "+held+" held · "+crossing+" crossing · "+arrived+"/4 arrived";
}
