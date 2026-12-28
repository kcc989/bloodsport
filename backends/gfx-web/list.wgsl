// Same perspective convention as gfx.Camera and mesh.wgsl.
struct Pass {
    right: vec4f, up: vec4f, forward: vec4f, eye: vec4f,
    clear: vec4f, sun: vec4f,
}
struct Draw { range: vec4u, x: vec4f, y: vec4f, z: vec4f }
@group(0) @binding(0) var<uniform> camera: Pass;
@group(0) @binding(1) var<storage,read> draws: array<Draw>;
@group(0) @binding(2) var<uniform> paint: vec4f;
struct Surface { @builtin(position) clip: vec4f, @location(0) world: vec3f }

@vertex fn project(@location(0) p: vec3f, @builtin(instance_index) index: u32) -> Surface {
    let item = draws[index];
    let q = vec4f(p,1);
    let world = vec3f(dot(q,item.x),dot(q,item.y),dot(q,item.z));
    let v = world - camera.eye.xyz;
    let z = dot(camera.forward.xyz,v);
    let near = camera.forward.w;
    let far = camera.eye.w;
    return Surface(vec4f(dot(camera.right.xyz,v)*camera.right.w,
                         dot(camera.up.xyz,v)*camera.up.w,
                         (z-near)*far/(far-near),z),world);
}

@fragment fn shade(in: Surface) -> @location(0) vec4f {
    let normal = normalize(cross(dpdy(in.world),dpdx(in.world)));
    let sun = max(dot(normal,normalize(camera.sun.xyz)),0.0);
    return vec4f(paint.rgb * mix(camera.sun.w+0.8*sun,1.0,paint.a),1.0);
}

@fragment fn ink(in: Surface) -> @location(0) vec4f {
    return vec4f(paint.rgb,1.0);
}
