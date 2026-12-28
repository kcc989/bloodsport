@group(0) @binding(0) var<storage,read> particles:array<vec4u>;
@group(0) @binding(1) var stripes:texture_2d<f32>;
struct V { @builtin(position) p:vec4f, @location(0) @interpolate(flat) seed:u32 }
@vertex fn vs(@builtin(vertex_index) v:u32,@builtin(instance_index) i:u32) -> V {
    let corner=array<vec2f,6>(vec2f(-1,-1),vec2f(1,-1),vec2f(1,1),vec2f(-1,-1),vec2f(1,1),vec2f(-1,1));
    let row=particles[i];
    let xy=vec2f(row.xy)+corner[v]*f32(2u+((row.z>>5u)&1u));
    return V(vec4f(xy/vec2f(256,-160)+vec2f(-1,1),0,1),row.z);
}
@fragment fn fs(v:V) -> @location(0) vec4f {
    let hot=textureLoad(stripes,vec2i(i32(v.seed&3u),0),0).r>0.5;
    return unpack4x8unorm(select(0xffba813cu,0xff7392f7u,hot));
}
