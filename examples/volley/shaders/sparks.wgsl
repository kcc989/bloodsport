// Sparks and the trail of the ball. They add light and hide nothing.
struct Rows { r:array<vec4f,20> }
struct Spark { place:vec4f, light:vec4f }
@group(0) @binding(0) var<uniform> u:Rows;
@group(0) @binding(1) var<storage,read> sparks:array<Spark>;
struct Out { @builtin(position) p:vec4f, @location(0) uv:vec2f, @location(1) light:vec3f }

@vertex fn vs(@builtin(vertex_index) i:u32,@builtin(instance_index) k:u32) -> Out {
    let uv=array<vec2f,6>(vec2f(-1,-1),vec2f(1,-1),vec2f(-1,1),vec2f(-1,1),vec2f(1,-1),vec2f(1,1))[i];
    let s=sparks[k];
    let from_=s.place.xyz-u.r[0].xyz;
    let depth=-from_.z;
    if (depth<.4 || s.place.w<=0.) { return Out(vec4f(0,0,2,1),uv,vec3f(0)); }
    let p=(from_.xy+uv*s.place.w)*2.*u.r[0].w/u.r[1].xy;
    return Out(vec4f(p,.5*depth,depth),uv,s.light.rgb);
}
@fragment fn fs(v:Out) -> @location(0) vec4f {
    let d=max(0.,1.-dot(v.uv,v.uv));
    return vec4f(v.light*d*d,0);
}
