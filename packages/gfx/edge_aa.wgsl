// Spatial reconstruction for opaque linear RGB. Rec.709 weights from
// Bloodshot src/core/luma.blood at 9cd73ba (MIT, vendor/bloodshot/LICENSE).
@group(0) @binding(0) var source:texture_2d<f32>;
@group(0) @binding(1) var<uniform> key:vec4f;

@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
fn sample_at(p:vec2i) -> vec3f {
    return textureLoad(source,clamp(p,vec2i(0),vec2i(textureDimensions(source))-1),0).rgb;
}
fn luma(c:vec3f) -> f32 {
    return dot(c,vec3f(.2126,.7152,.0722));
}
@fragment fn fs(@builtin(position) pixel:vec4f) -> @location(0) vec4f {
    let p=vec2i(pixel.xy);
    let center=textureLoad(source,p,0);
    if key.z==0 { return center; }
    let x=vec2i(1,0);
    let y=vec2i(0,1);
    let left=sample_at(p-x);
    let right=sample_at(p+x);
    let top=sample_at(p-y);
    let bottom=sample_at(p+y);
    let c=luma(center.rgb);
    let l=luma(left);
    let r=luma(right);
    let u=luma(top);
    let d=luma(bottom);
    let peak=max(c,max(max(l,r),max(u,d)));
    let span=peak-min(c,min(min(l,r),min(u,d)));
    if span<=max(key.x,key.y*peak) { return center; }

    // Choose the less variable axis by summing adjacent differences
    // over all three rows and columns. This also handles thin ridges,
    // where signed gradients on the two sides would cancel.
    let ul=luma(sample_at(p-x-y));
    let ur=luma(sample_at(p+x-y));
    let dl=luma(sample_at(p-x+y));
    let dr=luma(sample_at(p+x+y));
    let dx=abs(ul-u)+abs(ur-u)+abs(l-c)+abs(r-c)+abs(dl-d)+abs(dr-d);
    let dy=abs(ul-l)+abs(dl-l)+abs(u-c)+abs(d-c)+abs(ur-r)+abs(dr-r);
    let alongX=dx<=dy;
    let a=select(top,left,alongX);
    let b=select(bottom,right,alongX);
    let da=luma(a)-c;
    let db=luma(b)-c;
    // Protect an isolated peak or trough when both taps lie across it.
    let ridge=select(0.,min(abs(da),abs(db))/span,da*db>0);
    let weight=.25*key.z*(1-key.w*ridge);
    return vec4f(mix(center.rgb,(a+b)*.5,2*weight),center.a);
}
