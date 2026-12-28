@group(0) @binding(0) var depth:texture_depth_2d;
@group(0) @binding(1) var shadowSampler:sampler_comparison;
@group(0) @binding(2) var albedo:texture_2d<f32>;
@group(0) @binding(3) var<uniform> light:vec4u;

@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}

@fragment fn fs(@builtin(position) pixel:vec4f) -> @location(0) vec4f {
    let p=vec2i(pixel.xy);
    let tile=(p-16+96)/96;
    let local=(p-16+96)%96;
    let center=abs(vec2f(local)-47.5);
    let edge=any(center>vec2f(46));
    let border=any(p<vec2i(16)) || any(p>=vec2i(496,304));
    let band=abs(center.x+center.y-48)<2;
    let index=select((tile.x+2*tile.y)%3,3,band);
    let base=textureLoad(albedo,vec2i(index,0),0).rgb;
    let shifted=pixel.xy-vec2f(f32(light.y)-16,4);
    let uv=shifted/vec2f(512,320);
    let ndc=vec3f(uv*vec2f(2,-2)+vec2f(-1,1),0.75);
    let amount=gfx_visibility(depth,shadowSampler,ndc,0.001,light.x==2);
    let lit=base*mix(vec3f(0.07,0.105,0.21),vec3f(1),amount);
    let color=select(lit,vec3f(0.012,0.031,0.048),border || edge);
    return vec4f(gfx_to_srgb(color),1);
}
