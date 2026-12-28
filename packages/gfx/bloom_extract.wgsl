// Bloodshot's scene-linear branch. Threshold before averaging the footprint.
@group(0) @binding(1) var<uniform> key:vec4f;
@fragment fn fs(v:BloomPixel) -> @location(0) vec4f {
    var sum=vec3f(0);
    for (var i=0u;i<4u;i++) {
        let c=radiance(2u*vec2u(v.p.xy)+vec2u(i&1u,i>>1u));
        let peak=max(c.r,max(c.g,c.b));
        let soft=clamp(peak-key.x+key.y,0,2*key.y);
        let excess=max(peak-key.x,soft*soft/max(4*key.y,1e-20));
        sum+=c*(excess/max(peak,1e-5));
    }
    return vec4f(min(sum*.25,vec3f(65504)),1);
}
