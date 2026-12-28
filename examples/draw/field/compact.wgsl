// bm_hash from Bloodshot src/shading/stamps/shader_registry.blood, MIT.
fn bm_hash(seed:u32) -> u32 {
    var x=(seed^61u)^(seed>>16u);
    x*=9u;
    x^=x>>4u;
    x*=668265261u;
    return x^(x>>15u);
}
@group(0) @binding(0) var<uniform> settings:array<vec4u,2>;
@group(0) @binding(1) var<storage,read> seeds:array<u32>;
@group(0) @binding(2) var<storage,read_write> particles:array<vec4u>;
@group(0) @binding(3) var<storage,read_write> draws:array<atomic<u32>>;
@compute @workgroup_size(64) fn cs(@builtin(global_invocation_id) gid:vec3u) {
    let i=gid.x;
    if(i>=settings[1].x || i>=arrayLength(&seeds) || i>=arrayLength(&particles)) { return; }
    let focus=settings[0];
    let h=bm_hash(seeds[i]+focus.w);
    let center=vec2u(i%64u,i/64u)*8u+3u+vec2u(h%3u,(h/4u)%3u);
    let delta=vec2i(center)-vec2i(focus.xy);
    if (delta.x*delta.x+delta.y*delta.y>i32(focus.z*focus.z)) { return; }
    let dst=atomicAdd(&draws[1],1u);
    particles[dst]=vec4u(center,h,i);
    atomicAdd(&draws[5],1u);
}
