@group(0) @binding(1) var bilinear:sampler;
@group(0) @binding(2) var detail:texture_2d<f32>;
@fragment fn fs(v:BloomPixel) -> @location(0) vec4f {
    let d=.5/vec2f(textureDimensions(src));
    let e=d*vec2f(1,-1);
    let x=vec2f(2*d.x,0);
    let y=vec2f(0,2*d.y);
    let s=textureSample(src,bilinear,v.uv+d)+textureSample(src,bilinear,v.uv-d)
         +textureSample(src,bilinear,v.uv+e)+textureSample(src,bilinear,v.uv-e);
    let up=(2*s+textureSample(src,bilinear,v.uv+x)+textureSample(src,bilinear,v.uv-x)
              +textureSample(src,bilinear,v.uv+y)+textureSample(src,bilinear,v.uv-y))/12;
    return min(mix(textureLoad(detail,vec2i(v.p.xy),0),up,.71),vec4f(65504));
}
