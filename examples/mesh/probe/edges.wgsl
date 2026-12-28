// Application shader. Binding zero is the unfiltered scene color.
@group(0) @binding(0) var scene: texture_2d<f32>;

@vertex fn screen(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
    let corner = array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i];
    return vec4f(corner,0,1);
}
fn sample_at(p: vec2i) -> vec3f {
    let hi = vec2i(textureDimensions(scene))-1;
    return textureLoad(scene,clamp(p,vec2i(0),hi),0).rgb;
}
@fragment fn plain(@builtin(position) pos: vec4f) -> @location(0) vec4f {
    return vec4f(sample_at(vec2i(pos.xy)),1);
}
@fragment fn contour(@builtin(position) pos: vec4f) -> @location(0) vec4f {
    let p = vec2i(pos.xy);
    let x = sample_at(p+vec2i(1,0))-sample_at(p-vec2i(1,0));
    let y = sample_at(p+vec2i(0,1))-sample_at(p-vec2i(0,1));
    let edge = smoothstep(0.035,0.48,dot(x,x)+dot(y,y));
    let c = sample_at(p);
    let uv = pos.xy/vec2f(textureDimensions(scene))-0.5;
    let graded = c*vec3f(1.06,1.03,1.09)*(1.0-0.92*dot(uv,uv));
    return vec4f(mix(graded,vec3f(0.52,0.92,1.0),edge*0.76),1);
}
