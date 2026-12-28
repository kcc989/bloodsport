// Shared fullscreen triangle. Append one bloom_*.wgsl stage per module.
// Adapted from Bloodshot src/mac/shaders/bloom.metal.inc, MIT,
// 9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96 (vendor/bloodshot/LICENSE).
struct BloomPixel { @builtin(position) p:vec4f, @location(0) uv:vec2f }
@vertex fn vs(@builtin(vertex_index) i:u32) -> BloomPixel {
    let xy=array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i];
    return BloomPixel(vec4f(xy,0,1),xy*vec2f(.5,-.5)+.5);
}
@group(0) @binding(0) var src:texture_2d<f32>;

fn radiance(p:vec2u) -> vec3f {
    let v=textureLoad(src,min(p,textureDimensions(src)-1u),0).rgb;
    return select(vec3f(0),v,bitcast<vec3u>(v)<vec3u(0x7f800000u));
}
