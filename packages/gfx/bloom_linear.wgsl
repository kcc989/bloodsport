// Full-resolution intermediate, before tone mapping or transfer encoding.
// Use opaque input after compositing premultiplied surfaces and particles.
@group(0) @binding(1) var bilinear:sampler;
@group(0) @binding(2) var glow:texture_2d<f32>;
@group(0) @binding(3) var<uniform> key:vec4f;
@fragment fn fs(v:BloomPixel) -> @location(0) vec4f {
    let light=radiance(vec2u(v.p.xy))+key.z*textureSample(glow,bilinear,v.uv).rgb;
    return vec4f(min(key.w*light,vec3f(65504)),1);
}
