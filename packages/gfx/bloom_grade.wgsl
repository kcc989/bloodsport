// Include shadow.wgsl for the shared Bloodshot transfer function.
@group(0) @binding(1) var bilinear:sampler;
@group(0) @binding(2) var glow:texture_2d<f32>;
@group(0) @binding(3) var<uniform> key:vec4f;
@fragment fn fs(v:BloomPixel) -> @location(0) vec4f {
    let light=radiance(vec2u(v.p.xy))+key.z*textureSample(glow,bilinear,v.uv).rgb;
    let c=key.w*light;
    return vec4f(gfx_to_srgb(c/(1+c)),1);
}
