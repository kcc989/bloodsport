// In-place independent records, same 64-byte ParticleInst ABI as particles.wgsl.
struct Particle {
    position_size:vec4f, velocity_rotation:vec4f, rgba:vec4f,
    index:vec2u, age:f32, life:f32,
}
struct Step { motion:vec4f, force:vec3f, count:u32 }
@group(0) @binding(0) var<uniform> step:Step;
@group(0) @binding(1) var<storage,read_write> state:array<Particle>;
@compute @workgroup_size(64) fn cs(@builtin(global_invocation_id) id:vec3u) {
    let i=id.x;
    if i>=min(step.count,arrayLength(&state)) || step.motion.w==0 { return; }
    let p=state[i];
    if p.age>=p.life { return; }
    let age=min(p.life,p.age+step.motion.w);
    state[i].age=age;
    // Retire at the first non-live sample. Keep the last live position.
    if age>=p.life { return; }
    let velocity=p.velocity_rotation.xyz;
    let next=p.position_size.xyz+velocity*step.motion.x+step.force*step.motion.y;
    state[i].position_size=vec4f(next,p.position_size.w);
    state[i].velocity_rotation=vec4f(velocity*step.motion.z+step.force*step.motion.x,p.velocity_rotation.w);
}
