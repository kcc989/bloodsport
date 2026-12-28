// For the color pass, use this vertex projection and interpolate depth.x.
// The motion pass follows Bloodshot motion_vectors (see temporal.wgsl).
struct View {
    current:mat4x4f, previous:mat4x4f,
    depth:vec4f, previous_depth:vec4f,
    frame:vec4f, trust:vec4f,
}
@group(0) @binding(0) var<uniform> view:View;
struct Surface {
    @builtin(position) position:vec4f,
    @location(0) prior:vec4f,
    @location(1) depth:vec2f,
}
fn project_pair(point:vec3f, old:vec3f) -> Surface {
    let p=vec4f(point,1);
    let q=vec4f(select(point,old,view.trust.x>0),1);
    var clip=view.current*p;
    let shift=vec2f(2,-2)*view.frame.zw/view.frame.xy*clip.w;
    clip=vec4f(clip.xy+shift,clip.zw);
    return Surface(clip,view.previous*q,vec2f(dot(view.depth,p),dot(view.previous_depth,q)));
}
@vertex fn vs(@location(0) point:vec3f,@location(1) old:vec3f) -> Surface {
    return project_pair(point,old);
}
@fragment fn fs(s:Surface) -> @location(0) vec4f {
    // Perspective interpolation reconstructs the corresponding old clip
    // point. Only now divide by its own w, after interpolating.
    let h=s.prior;
    if view.trust.x<=0 || !(h.w>1e-6 && h.z>=0 && h.z<=h.w &&
        all(abs(h.xy)<=vec2f(h.w)) && all(s.depth>vec2f(0)) && all(s.depth<=vec2f(65504))) {
        return vec4f(0);
    }
    let pixel=(h.xy/h.w*vec2f(.5,-.5)+.5)*view.frame.xy;
    return vec4f(pixel-(s.position.xy-view.frame.zw),s.depth.y,view.trust.x);
}
