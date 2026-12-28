// Geometry in the bridge's 640 by 384 design coordinates.
struct Scene { camera:vec4f, sample_key:vec4f }
@group(0) @binding(0) var<uniform> scene:Scene;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
fn world(pixel:vec2f) -> vec2f {
    return pixel*scene.camera.x+vec2f(scene.camera.y,0);
}
fn local(p:vec2f) -> vec2f {
    return vec2f(p.x-scene.camera.w,p.y-(232-.092*p.x)+27);
}
fn carriage(q:vec2f) -> bool {
    return length(max(abs(q)-vec2f(43,12),vec2f(0)))<=4;
}
