// Application grade. Use a common luminance shoulder and retain hue.
@group(0) @binding(0) var composed:texture_2d<f32>;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) p:vec4f) -> @location(0) vec4f {
    let c=textureLoad(composed,vec2i(p.xy),0).rgb;
    let y=dot(c,vec3f(.2126,.7152,.0722));
    return vec4f(gfx_to_srgb(c/(1+y)),1);
}
