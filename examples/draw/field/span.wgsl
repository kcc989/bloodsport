// Deliberately point-sampled hard edges. The reference evaluates the
// identical scene at sixteen regular subpixel locations in linear RGB.
@group(0) @binding(0) var<uniform> view:vec4u;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
fn chart(p:vec2f) -> vec3f {
    let n=u32(p.x)/128;
    let slope=array<f32,5>(0.,.125,.375,.625,.875)[n];
    let w=array<f32,4>(1.,2.5,9.,4.)[u32(p.y)/96];
    let t=p.y-slope*(p.x-128*f32(n));
    let stripe=fract(t/24)*24<w;
    if p.y>=288 { return vec3f(select(.50,.54,stripe)); }
    return vec3f(select(.008,.98,stripe));
}
@fragment fn fs(@builtin(position) pos:vec4f) -> @location(0) vec4f {
    let count=clamp(view.y,1u,4u);
    var sum=vec3f(0);
    for(var j=0u;j<count;j++) {
        for(var i=0u;i<count;i++) {
            let p=floor(pos.xy)+(vec2f(f32(i),f32(j))+.5)/f32(count);
            if view.x==1 { sum+=chart(p); } else { sum+=city(p); }
        }
    }
    return vec4f(sum/f32(count*count),1);
}
