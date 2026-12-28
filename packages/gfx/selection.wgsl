// Optional visible-object variant of outline.wgsl. Unfiltered linear
// RGBA8 IDs share the color pass's sample positions and depth test.
struct Style {
    ink:vec4f, threshold:f32, feather:f32, radius:u32, reversed:u32,
    selected:u32
}
@group(0) @binding(0) var scene:texture_2d<f32>;
@group(0) @binding(1) var depth:texture_depth_2d;
@group(0) @binding(2) var ids:texture_2d<f32>;
@group(0) @binding(3) var<uniform> style:Style;

@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
fn object_id(p:vec2i) -> u32 {
    let bytes=vec3u(round(textureLoad(ids,p,0).rgb*255));
    return bytes.r | (bytes.g<<8u) | (bytes.b<<16u);
}
@fragment fn fs(@builtin(position) pixel:vec4f) -> @location(0) vec4f {
    let p=vec2i(pixel.xy);
    let base=textureLoad(scene,p,0);
    if style.ink.a==0 || style.selected==0u || object_id(p)!=style.selected { return base; }
    let size=vec2i(textureDimensions(depth));
    let center=textureLoad(depth,p,0);
    let signZ=select(1.,-1.,style.reversed!=0u);
    let axes=array<vec2i,4>(vec2i(1,0),vec2i(0,1),vec2i(1,1),vec2i(1,-1));
    var gap=-2.;
    for(var i=0;i<8;i++) {
        let step=axes[i%4]*select(-1,1,i<4);
        let r=i32(clamp(style.radius,1u,4u));
        let radius=select(r,(r*7+5)/10,i%4>=2);
        for(var k=1;k<=radius;k++) {
            let q=p+step*k;
            if any(q<vec2i(0)) || any(q>=size) { break; }
            if object_id(q)!=style.selected {
                // Never search past a foreground occluder for distant background.
                gap=max(gap,signZ*(textureLoad(depth,q,0)-center));
                break;
            }
        }
    }
    var mask=select(0.,1.,gap>style.threshold);
    if style.feather>0 { mask=smoothstep(0.,1.,(gap-style.threshold)/style.feather); }
    return vec4f(mix(base.rgb,style.ink.rgb,mask*style.ink.a),base.a);
}
