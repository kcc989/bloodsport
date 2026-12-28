@group(0) @binding(0) var<storage,read> particles:array<vec4u>;
@vertex fn vs(@location(0) corner:vec2f,@builtin(instance_index) i:u32) -> @builtin(position) vec4f {
    let xy=vec2f(particles[i].xy)+corner;
    return vec4f(xy/vec2f(256,-160)+vec2f(-1,1),0,1);
}
@fragment fn fs() -> @location(0) vec4f { return unpack4x8unorm(0xffb3edffu); }
