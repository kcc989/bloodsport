// Inverse-transform a receiver point and sample a straight-alpha decal.
// Bind an sRGB texture for encoded source RGB. Both arguments are linear.
struct Decal { center:vec2f, inverseSize:vec2f, axis:vec2f, opacity:f32, pad:u32 }
fn gfx_decal(base:vec3f,p:vec2f,d:Decal,image:texture_2d<f32>) -> vec3f {
    let offset=p-d.center;
    let local=vec2f(dot(offset,d.axis),dot(offset,vec2f(-d.axis.y,d.axis.x)));
    let uv=local*d.inverseSize+0.5;
    if(any(uv<vec2f(0)) || any(uv>=vec2f(1))) { return base; }
    let label=textureLoad(image,vec2i(uv*vec2f(textureDimensions(image))),0);
    return mix(base,label.rgb,label.a*d.opacity);
}
