@group(0) @binding(1) var bilinear:sampler;
@fragment fn fs(v:BloomPixel) -> @location(0) vec4f {
    let d=1/vec2f(textureDimensions(src));
    let e=d*vec2f(1,-1);
    var s=4*textureSample(src,bilinear,v.uv);
    s+=textureSample(src,bilinear,v.uv+d)+textureSample(src,bilinear,v.uv-d);
    s+=textureSample(src,bilinear,v.uv+e)+textureSample(src,bilinear,v.uv-e);
    return min(s*.125,vec4f(65504));
}
