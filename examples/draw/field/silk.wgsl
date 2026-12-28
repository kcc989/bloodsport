struct Finish { decal:Decal, lamp:vec4u }
@group(0) @binding(0) var depth:texture_depth_2d;
@group(0) @binding(1) var tap:sampler_comparison;
@group(0) @binding(2) var emblem:texture_2d<f32>;
@group(0) @binding(3) var<uniform> material:Finish;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) pixel:vec4f) -> @location(0) vec4f {
    let p=pixel.xy;
    let offset=vec2f(material.lamp.xy)-p;
    let falloff=1.0/(1.0+dot(offset,offset)/9000.0);
    let uv=(p-vec2f(6,10))/vec2f(512,320);
    let light=gfx_visibility(depth,tap,vec3f(uv*vec2f(2,-2)+vec2f(-1,1),0.75),0.001,true);
    let radius=length(p-vec2f(256,160));
    let seam=abs(fract((radius+8)/32)-0.5);
    let base=mix(vec3f(0.025,0.105,0.16),vec3f(0.075,0.235,0.30),1.0-smoothstep(0.0,0.04,seam));
    let dye=gfx_decal(base,p,material.decal,emblem);
    let ambient=vec3f(0.12,0.19,0.26);
    let sun=vec3f(0.32,0.47,0.56)*light;
    let lamp=vec3f(3.2,1.4,0.44)*falloff;
    return vec4f(dye*(ambient+sun+lamp),1);
}
