// bm_to_srgb adapted from Bloodshot src/shading/stamps/shader_registry.blood
// at 9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96 (MIT, vendor/bloodshot/LICENSE).
// Apply once for a non-sRGB presentation target. Never encode alpha.
fn gfx_to_srgb(linear: vec3f) -> vec3f {
    let c=clamp(linear,vec3f(0),vec3f(1));
    return select(1.055*pow(c,vec3f(1.0/2.4))-0.055,12.92*c,c<=vec3f(0.0031308));
}

// Light coordinates use WebGPU NDC, with positive Y up and depth 0..1.
// The sampler controls comparison and nearest vs bilinear taps.
fn gfx_visibility(map: texture_depth_2d, cmp: sampler_comparison, ndc: vec3f,
                  bias: f32, wide: bool) -> f32 {
    if (any(abs(ndc.xy)>=vec2f(1)) || ndc.z<0 || ndc.z>1) { return 1; }
    let uv=ndc.xy*vec2f(0.5,-0.5)+0.5;
    let z=ndc.z-bias;
    if (!wide) { return textureSampleCompareLevel(map,cmp,uv,z); }
    let step=1.0/vec2f(textureDimensions(map));
    var sum=0.0;
    for (var j=-1; j<=1; j++) {
        for (var i=-1; i<=1; i++) {
            sum+=textureSampleCompareLevel(map,cmp,uv+vec2f(f32(i),f32(j))*step,z);
        }
    }
    return sum/9;
}
