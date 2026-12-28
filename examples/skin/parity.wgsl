// Compute-only conformance test for the packed Blood animation ABI.
// Each workgroup row consumes one independently timed palette.
struct BindVertex {
    position: vec4f,
    normal: vec4f,
    joints: vec4u,
    weights: vec4f,
}
struct Surface { position: vec4f, normal: vec4f }
@group(0) @binding(0) var<storage, read> bind: array<BindVertex>;
@group(0) @binding(1) var<storage, read> palettes: array<mat4x4f>;
@group(0) @binding(2) var<storage, read_write> output: array<Surface>;

struct Joint { x: vec4f, y: vec4f, z: vec4f }
@group(0) @binding(3) var<storage, read> compact: array<Joint>;

@compute @workgroup_size(64)
fn compareRows(@builtin(global_invocation_id) id: vec3u, @builtin(num_workgroups) groups: vec3u) {
    let count = arrayLength(&bind);
    if (id.x >= count) { return; }
    let row = bind[id.x];
    let base = id.y * (arrayLength(&compact) / groups.y);
    var rows = mat3x4f();
    for (var k = 0u; k < 4u; k++) {
        let j = compact[base + row.joints[k]];
        rows += mat3x4f(j.x,j.y,j.z) * row.weights[k];
    }
    rows *= 1.0 / dot(row.weights,vec4f(1.0));
    let m = transpose(mat4x4f(rows[0],rows[1],rows[2],vec4f(0,0,0,1)));
    output[id.y * count + id.x] = surface(row,m);
}

@compute @workgroup_size(64)
fn compare(@builtin(global_invocation_id) id: vec3u, @builtin(num_workgroups) groups: vec3u) {
    let count = arrayLength(&bind);
    if (id.x >= count) { return; }
    let row = bind[id.x];
    let base = id.y * (arrayLength(&palettes) / groups.y);
    var m = mat4x4f();
    for (var k = 0u; k < 4u; k++) {
        m += palettes[base + row.joints[k]] * row.weights[k];
    }
    m *= 1.0 / dot(row.weights,vec4f(1.0));
    output[id.y * count + id.x] = surface(row,m);
}

fn surface(row: BindVertex, m: mat4x4f) -> Surface {
    let x = m[0].xyz;
    let y = m[1].xyz;
    let z = m[2].xyz;
    let cof = mat3x3f(cross(y,z),cross(z,x),cross(x,y));
    let n = normalize(cof * row.normal.xyz) * sign(dot(x,cof[0]));
    return Surface(m * row.position,vec4f(n,0.0));
}
