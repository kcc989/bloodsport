// Same perspective Camera as lit.wgsl. Keep simulation records in world space.
struct View {
    right:vec4f, up:vec4f, forward:vec4f, eye:vec4f,
    extent:vec2f, near_fade:f32, count:u32,
}
struct Particle {
    position_size:vec4f, velocity_rotation:vec4f, rgba:vec4f,
    index:vec2u, age:f32, life:f32,
}
@group(0) @binding(0) var<uniform> view:View;
@group(0) @binding(1) var<storage,read> world:array<Particle>;
@group(0) @binding(2) var<storage,read_write> projected:array<Particle>;
@compute @workgroup_size(64) fn cs(@builtin(global_invocation_id) id:vec3u) {
    let i=id.x;
    if i>=view.count || i>=arrayLength(&projected) { return; }
    var out:Particle;
    if i<arrayLength(&world) {
        let p=world[i];
        let v=p.position_size.xyz-view.eye.xyz;
        let z=dot(view.forward.xyz,v);
        // A camera-plane disc has constant axial depth. Clip before division.
        if z>=view.forward.w && z<=view.eye.w && p.age<p.life && p.position_size.w>0 {
            let ndc=vec2f(dot(view.right.xyz,v)*view.right.w,-dot(view.up.xyz,v)*view.up.w)/z;
            let diameter=p.position_size.w*view.up.w*.5*view.extent.y/z;
            out=p;
            out.position_size=vec4f((ndc*.5+.5)*view.extent,z,diameter);
            if view.near_fade>0 {
                out.rgba*=saturate((z-view.forward.w)/view.near_fade);
            }
        }
    }
    // Clear clipped slots even when reprojecting into a previously visible prefix.
    projected[i]=out;
}
