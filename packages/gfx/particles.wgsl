// Sprite axis and coverage adapted from Bloodshot src/mac/shaders/particle.metal.inc
// at 9cd73ba (MIT, vendor/bloodshot/LICENSE). Pixel units, premultiplied linear ink.
struct ParticleInst {
    position_size:vec4f, velocity_rotation:vec4f, rgba:vec4f,
    index:vec2u, age_s:f32, life_s:f32
}
struct ParticleView { size:vec2f, streak_s:f32, count:u32 }
@group(0) @binding(0) var<uniform> view:ParticleView;
@group(0) @binding(1) var<storage,read> source:array<ParticleInst>;
@group(0) @binding(2) var<storage,read_write> visible:array<ParticleInst>;
@group(0) @binding(3) var<storage,read_write> args:array<u32>;

fn trail(p:ParticleInst) -> vec2f {
    return clamp(p.velocity_rotation.xy*view.streak_s,vec2f(-1e7),vec2f(1e7));
}
fn radius(p:ParticleInst) -> f32 { return min(p.position_size.w*0.5,1e7); }

// Inclusive prefix sum keeps transparent instances in caller order.
var<workgroup> prefix:array<u32,128>;
@compute @workgroup_size(128) fn cs(@builtin(local_invocation_index) i:u32) {
    var keep=false;
    if(i<min(view.count,arrayLength(&source))) {
        let p=source[i];
        let head=p.position_size.xy;
        let end=head-trail(p);
        let pad=radius(p)+0.5;
        keep=radius(p)>0 && p.rgba.a>0 && all(max(head,end)+pad>vec2f(0)) &&
             all(min(head,end)-pad<view.size);
    }
    prefix[i]=select(0u,1u,keep);
    workgroupBarrier();
    for(var step=1u;step<128u;step*=2u) {
        var add=0u;
        if(i>=step) { add=prefix[i-step]; }
        workgroupBarrier();
        prefix[i]+=add;
        workgroupBarrier();
    }
    if(keep && prefix[i]<=arrayLength(&visible)) { visible[prefix[i]-1u]=source[i]; }
    if(i==127u) {
        args[0]=6;
        args[1]=min(prefix[i],arrayLength(&visible));
        args[2]=0;
        args[3]=0;
    }
}

struct Sprite {
    @builtin(position) position:vec4f,
    @location(0) local:vec2f,
    @location(1) @interpolate(flat) radius_tail:vec2f,
    @location(2) @interpolate(flat) rgba:vec4f
}
@vertex fn vs(@builtin(vertex_index) vertex:u32,@builtin(instance_index) i:u32) -> Sprite {
    let p=source[i];
    let v=array<u32,6>(0,1,2,2,1,3)[vertex];
    let d=trail(p);
    let tail=length(d);
    var axis=vec2f(1,0);
    if(tail>0) { axis=d/tail; }
    let r=radius(p);
    let pad=r+0.5;
    let local=vec2f(select(-tail-pad,pad,(v&1u)!=0),select(-pad,pad,(v&2u)!=0));
    let xy=p.position_size.xy+axis*local.x+vec2f(-axis.y,axis.x)*local.y;
    let ndc=xy/view.size*vec2f(2,-2)+vec2f(-1,1);
    return Sprite(vec4f(ndc,0,1),local,vec2f(r,tail),p.rgba);
}
@fragment fn fs(v:Sprite) -> @location(0) vec4f {
    var delta=v.local;
    delta.x-=clamp(delta.x,-v.radius_tail.y,0.0);
    let coverage=saturate(v.radius_tail.x+0.5-length(delta));
    return v.rgba*(coverage*saturate(2*v.radius_tail.x));
}
