// Opaque linear composite. Device depth is affine across a planar triangle.
// Opposing samples cancel its slope and give a signed response at occlusions.
struct Style { ink:vec4f, threshold:f32, feather:f32, radius:u32, reversed:u32 }
@group(0) @binding(0) var scene:texture_2d<f32>;
@group(0) @binding(1) var depth:texture_depth_2d;
@group(0) @binding(2) var<uniform> style:Style;

@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) pixel:vec4f) -> @location(0) vec4f {
    let p=vec2i(pixel.xy);
    let base=textureLoad(scene,p,0);
    if style.ink.a==0 { return base; }
    let size=vec2i(textureDimensions(depth));
    let center=textureLoad(depth,p,0);
    let signZ=select(1.,-1.,style.reversed!=0u);
    let axes=array<vec2i,4>(vec2i(1,0),vec2i(0,1),vec2i(1,1),vec2i(1,-1));
    var edge=0.;
    for(var i=0;i<4;i++) {
        let step=axes[i];
        let r=i32(clamp(style.radius,1u,4u));
        let radius=select(r,(r*7+5)/10,i>=2);
        for(var k=1;k<=radius;k++) {
            let delta=step*k;
            // Skip truncated pairs so flat surfaces do not acquire a frame.
            if any(p<abs(delta)) || any(p+abs(delta)>=size) { break; }
            let a=textureLoad(depth,p+delta,0);
            let b=textureLoad(depth,p-delta,0);
            edge=max(edge,signZ*((a-center)+(b-center)));
        }
    }
    var mask=select(0.,1.,edge>style.threshold);
    if style.feather>0 {
        mask=smoothstep(0.,1.,(edge-style.threshold)/style.feather);
    }
    return vec4f(mix(base.rgb,style.ink.rgb,mask*style.ink.a),base.a);
}
