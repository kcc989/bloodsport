// Same immutable Bind and affine Joint ABI as backends/gfx-web/lit.wgsl.
// Corresponding local positions are tightly packed for motion_layout().
struct Bind {
    position:vec3f,
    joints:array<u32,4>,
    weights:array<f32,4>,
    rgb:u32,
}
struct Joint { x:vec4f, y:vec4f, z:vec4f }
@group(0) @binding(0) var<storage,read> rows:array<Bind>;
@group(0) @binding(1) var<storage,read> palettes:array<Joint>;
@group(0) @binding(2) var<storage,read_write> pairs:array<array<f32,6>>;

fn transform(m:Joint,p:vec4f) -> vec3f {
    return vec3f(dot(m.x,p),dot(m.y,p),dot(m.z,p));
}
@compute @workgroup_size(64)
fn cs(@builtin(global_invocation_id) id:vec3u) {
    let i=id.x;
    if i>=arrayLength(&pairs) { return; }
    // Never retain a previous frame's result for a malformed row.
    pairs[i]=array<f32,6>();
    let count=arrayLength(&palettes)/2u;
    if i>=arrayLength(&rows) || count*2u!=arrayLength(&palettes) { return; }
    let row=rows[i];
    let p=vec4f(row.position,1);
    var now=vec3f(0);
    var old=vec3f(0);
    var total=0.;
    for(var k=0u;k<4u;k++) {
        let joint=row.joints[k]&65535u;
        let w=row.weights[k];
        if joint>=count || !(w>=0 && w<=1) { return; }
        if w>0 {
            now+=transform(palettes[joint],p)*w;
            old+=transform(palettes[count+joint],p)*w;
            total+=w;
        }
    }
    if abs(total-1.)>.0001 { return; }
    now/=total;
    old/=total;
    pairs[i]=array<f32,6>(now.x,now.y,now.z,old.x,old.y,old.z);
}
