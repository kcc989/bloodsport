// Test-only reference. Each row is 24 vertices of XYZ position,
// mesh-space normal and tangent delta, followed by no padding.
@group(0) @binding(0) var<storage,read> streams:array<f32>;
@group(0) @binding(1) var<storage,read> weights:array<vec2f>;
@group(0) @binding(2) var<storage,read_write> output:array<f32>;
@compute @workgroup_size(32)
fn main(@builtin(global_invocation_id) id:vec3u) {
    if (id.x>=24u) {return;}
    let w = weights[id.y];
    let start = 9u*id.x;
    let row = 216u*id.y+start;
    for(var i=0u;i<9u;i++) {
        let k = start+i;
        output[row+i] = streams[k]+w.x*streams[216u+k]+w.y*streams[432u+k];
    }
    if (id.y>=arrayLength(&weights)/2u) {
        let x = output[row];
        output[row] = 0.002-output[row+1u];
        output[row+1u] = 0.003+x;
    }
}
