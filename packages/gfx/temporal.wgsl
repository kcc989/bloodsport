// Motion layout follows Bloodshot motion_vectors in src/mac/shaders/
// pathtrace_svgf.metal.inc at 9cd73ba (MIT). This is a single previous
// resolved image, not the path tracer's raw multi-exposure estimator.
struct Settings { weight:f32, absolute:f32, relative:f32, clip:u32 }
@group(0) @binding(0) var current:texture_2d<f32>;
@group(0) @binding(1) var previous:texture_2d<f32>;
@group(0) @binding(2) var motion:texture_2d<f32>;
@group(0) @binding(3) var<uniform> settings:Settings;

@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
fn finite(v:vec4f) -> bool {
    return all((bitcast<vec4u>(v)&vec4u(0x7f800000u))!=vec4u(0x7f800000u));
}
@fragment fn fs(@builtin(position) pos:vec4f) -> @location(0) vec4f {
    let p=vec2i(pos.xy);
    let now=textureLoad(current,p,0);
    if settings.weight==0 || now.a<=0 { return now; }
    let v=textureLoad(motion,p,0);
    if !finite(v) || v.w<=0 || v.z<=0 { return now; }
    let size=vec2i(textureDimensions(current));
    let q=vec2f(p)+v.xy;
    if any(q<vec2f(0)) || any(q>vec2f(size-1)) { return now; }
    let xy=vec2i(floor(q));
    let f=fract(q);
    let tolerance=settings.absolute+settings.relative*v.z;
    var total=0.;
    var history=vec3f(0);
    // Gate each bilinear tap before accumulation. Lost coverage lowers
    // trust instead of letting a single marginal tap supply the whole blend.
    for(var j=0;j<4;j++) {
        let offset=vec2i(j&1,j>>1);
        let w=select(1-f,f,offset==vec2i(1));
        let sample=textureLoad(previous,min(xy+offset,size-1),0);
        if finite(sample) && sample.a>0 && abs(sample.a-v.z)<=tolerance {
            total+=w.x*w.y;
            history+=sample.rgb*(w.x*w.y);
        }
    }
    if total<=0 { return now; }
    history/=total;
    if settings.clip!=0u {
        var lo=now.rgb;
        var hi=now.rgb;
        for(var y=-1;y<=1;y++) {
            for(var x=-1;x<=1;x++) {
                let tap=textureLoad(current,clamp(p+vec2i(x,y),vec2i(0),size-1),0);
                lo=min(lo,tap.rgb);
                hi=max(hi,tap.rgb);
            }
        }
        history=clamp(history,lo,hi);
    }
    let blend=settings.weight*saturate(v.w)*saturate(total);
    return vec4f(mix(now.rgb,history,blend),now.a);
}
