// The example reads the original linear colors and device depths for a CPU reference.
@group(0) @binding(0) var scene:texture_2d<f32>;
@group(0) @binding(1) var depth:texture_depth_2d;
@group(0) @binding(2) var<storage,read_write> records:array<vec4f>;
@compute @workgroup_size(8,8) fn cs(@builtin(global_invocation_id) i:vec3u) {
    let size=textureDimensions(scene);
    if any(i.xy>=size) { return; }
    records[i.y*size.x+i.x]=vec4f(textureLoad(scene,i.xy,0).rgb,textureLoad(depth,i.xy,0));
}
